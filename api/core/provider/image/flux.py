"""Flux 이미지 생성 프로바이더"""

import os
import uuid
from io import BytesIO
from typing import List, Optional
from urllib.parse import urlparse

import boto3
import replicate
import requests
from PIL import Image

from api.common.config.setting import get_common_key, get_config
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger
from api.core.prompt.image import multi_image_to_image_prompt_example
from api.core.provider.chat import chat_completion
from api.core.provider.image import ImageResponse
from api.core.provider.image.pixelcut import pixelcut_remove_background
from api.core.provider.image.util import (
    add_temporary_background,
    detect_transparency,
    enhance_prompt,
    get_s3_file_count,
    upload_image_to_s3_from_bytes,
    upload_image_to_s3_from_url,
)

logger = setup_logger(__name__)

# Replicate API 토큰 설정
if not os.environ.get("REPLICATE_API_TOKEN"):
    try:
        api_key = get_common_key()["REPLICATE_API_TOKEN"]
        os.environ["REPLICATE_API_TOKEN"] = api_key
        logger.info("Replicate API token loaded from settings")
    except Exception as e:
        logger.warning(f"Failed to load Replicate API token: {e}")


async def flux_image_generation(
    prompt: str,
    ref_image_url: Optional[str] = None,
    output_format: str = "png",
    aspect_ratio: str = "1:1",
    model: str = "flux-dev",
    s3_prefix: Optional[str] = None,
    num_samples: int = 1,
    prompt_upscaling: bool = False,
    **kwargs,
) -> List[dict]:
    """Flux 모델을 사용한 이미지 생성

    Args:
        prompt: 이미지 생성 프롬프트
        ref_image_url: 참조 이미지 URL
        output_format: 출력 형식
        aspect_ratio: 이미지 비율
        model: 모델명
        s3_prefix: S3 저장 경로
        num_samples: 생성할 이미지 개수
        prompt_upscaling: Flux API 내부 프롬프트 증강

    Returns:
        생성된 이미지 정보 딕셔너리 리스트 (url, idx 포함)
    """
    try:
        logger.info(f"Starting Flux generation with prompt length: {len(prompt)}, samples: {num_samples}")

        # aspect_ratio 검증
        _validate_aspect_ratio(aspect_ratio)

        results = []
        s3_resource = None

        # S3 설정이 있으면 초기화 및 기존 파일 개수 확인
        existing_file_count = 0
        if s3_prefix:
            s3_resource = boto3.resource("s3")
            existing_file_count = get_s3_file_count(s3_prefix)

        # chat_context 추출
        chat_context = kwargs.get("chat_context")

        for i in range(num_samples):
            # API 입력 구성
            input_params = await _construct_input(
                prompt, ref_image_url, output_format, aspect_ratio, chat_context, prompt_upscaling
            )

            # 이미지 인덱스 계산
            image_idx = existing_file_count + i + 1

            # Replicate API 호출
            result_url = await _call_flux_api(model, input_params)

            # S3 업로드 처리
            if s3_prefix and s3_resource:
                final_url = await upload_image_to_s3_from_url(
                    image_url=result_url,
                    s3_prefix=s3_prefix,
                    file_index=image_idx,
                    provider_name="flux",
                    output_format=output_format,
                    s3_resource=s3_resource,
                )
                results.append({"url": final_url, "idx": image_idx})
            else:
                results.append({"url": result_url, "idx": image_idx})

        logger.info(f"Flux image generation completed successfully, generated {len(results)} images")
        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in Flux generation: {str(e)}", exc_info=True)
        raise ServerError("Failed to generate image with Flux model")


async def flux_multi_image_to_image(
    request: str, image_urls: List[str], s3_prefix: str, num_samples: int = 1
) -> List[ImageResponse]:
    """여러 이미지를 조합하여 새로운 이미지 생성

    Args:
        request: 사용자 요청 텍스트
        image_urls: 입력 이미지 URL 리스트
        s3_prefix: S3 저장 경로
        num_samples: 생성할 이미지 개수

    Returns:
        ImageResponse 리스트
    """

    prompt_generation_template = """
<Role>
You are a skilled prompt engineer specializing in crafting effective prompts for multi-image to image generation models.

<Context>
You are tasked with creating an English-language prompt that Flux can use to generate an image based on multiple images.
- Avoid any modifications or additions not explicitly requested by the user, especially to key product features, logos, or brand elements.
- Pay special attention to any text (typography) in the image: ensure it is clear, legible, relevant, and only present if specifically requested. Do not add, change, or remove text unless the user's request is explicit.
You are given a list of image URLs and a prompt.
You need to create a prompt that will generate an image that is a combination of the images in the list, and the prompt.

The customer's request is enclosed below within triple backticks:
```{request}```

<Instructions>
- The prompt should be a combination of the images in the list and the prompt.
- Do not invent new elements that are not mentioned in the customer's request.
- Focus on the modifications requested while preserving the core elements of the original image(s).
- Do not alter or add any product details, logos, or text unless explicitly instructed.
- If the request involves text or typography, specify the exact wording, style, and placement as described by the user. Otherwise, avoid generating text in the image.

Your output should be a single, clean prompt in English suitable for the image generation model.

<Prompt Example>
{prompt_example}
"""

    s3_resource = boto3.resource("s3")

    # S3 디렉토리의 기존 이미지 파일 개수 확인
    existing_file_count = get_s3_file_count(s3_prefix=s3_prefix)

    # 입력 딕셔너리 구성
    input_dict = {f"input_image_{i+1}": url for i, url in enumerate(image_urls)}
    input_dict["aspect_ratio"] = "1:1"

    results = []
    for i in range(num_samples):
        # 프롬프트 생성
        try:
            flux_prompt = await chat_completion(
                user_message=prompt_generation_template.format(
                    request=request,
                    prompt_example=multi_image_to_image_prompt_example,
                )
            )
            input_dict["prompt"] = flux_prompt.content
        except Exception as e:
            logger.error(f"Failed to generate prompt for multi-image: {str(e)}")
            raise ServerError("프롬프트 생성 중 오류가 발생했습니다")

        try:
            # Replicate API 호출
            output = replicate.run("flux-kontext-apps/multi-image-kontext-pro", input=input_dict)
        except Exception as e:
            error_str = str(e)
            if "Invalid token" in error_str or "Unauthorized" in error_str:
                logger.error(f"Replicate API authentication error: {error_str}")
                raise ServerError("Replicate API 인증 실패")
            elif "rate limit" in error_str.lower():
                logger.error(f"Replicate API rate limit error: {error_str}")
                raise ServerError("Replicate API 요청 한도 초과")
            elif "timeout" in error_str.lower():
                logger.error(f"Replicate API timeout error: {error_str}")
                raise ServerError("Replicate API 타임아웃")
            else:
                logger.error(f"Replicate API call failed: {error_str}")
                raise ServerError(f"Replicate API 호출 실패: {error_str}")

        image_idx = existing_file_count + i + 1
        image_uuid = str(uuid.uuid4())
        file_path = os.path.join(s3_prefix, f"{image_idx}_multi_img2img_{image_uuid}.png")

        try:
            # 이미지를 S3에 업로드
            image_bytes = output.read()
            s3_resource.Object(get_config().S3_BUCKET, file_path).put(Body=image_bytes, ContentType="image/png")
            s3_resource.ObjectAcl(get_config().S3_BUCKET, file_path).put(ACL="public-read")
            s3_image_url = f"https://{get_config().S3_BUCKET}.s3.amazonaws.com/{file_path}"

            results.append(
                ImageResponse(image_url=s3_image_url, image_idx=image_idx, model="flux", prompt=flux_prompt.content)
            )
        except Exception as e:
            logger.error(f"Error occurred while uploading image to S3: {str(e)}")
            raise ServerError(f"S3 업로드 중 오류가 발생했습니다: {str(e)}")

    return results


async def flux_resize_image(
    image_url: str,
    target_width: int,
    target_height: int,
    s3_prefix: Optional[str] = "generative/tmp",
    tmp_s3_prefix: Optional[str] = None,
    num_samples: int = 1,
) -> List[ImageResponse]:
    """이미지 리사이즈 프로세스"""

    if target_width <= 0 or target_height <= 0:
        logger.error(f"Invalid target dimensions: {target_width}x{target_height}")
        raise ClientError("이미지 크기는 양수여야 합니다")

    if not tmp_s3_prefix:
        tmp_s3_prefix = s3_prefix.replace("/images", "/tmp") if "/images" in s3_prefix else f"{s3_prefix}/tmp"

    try:
        results = []

        for _ in range(num_samples):
            """이미지 투명도 탐지"""
            has_transparency = await detect_transparency(image_url)

            if not has_transparency:
                """배경이 불투명한 일반 이미지 리사이즈"""
                result = await _flux_resize_standard_image(
                    image_url=image_url,
                    target_width=target_width,
                    target_height=target_height,
                    s3_prefix=s3_prefix,
                    num_samples=1,
                )

                for item in result:
                    results.append(
                        ImageResponse(
                            image_url=item["url"],
                            image_idx=item["idx"],
                            model="flux",
                            prompt=f"Resized to {target_width}x{target_height}",
                        )
                    )
                continue

            """배경이 투명한 PNG 이미지 - 임시 배경색 추가 → 리사이즈 → 배경 제거"""
            temp_bg_url = await add_temporary_background(
                image_url=image_url, s3_prefix=tmp_s3_prefix, background_type="gray"
            )

            resized_result = await _flux_resize_standard_image(
                image_url=temp_bg_url,
                target_width=target_width,
                target_height=target_height,
                s3_prefix=s3_prefix,
                num_samples=1,
            )

            for resized_img in resized_result:
                try:
                    final_results = pixelcut_remove_background(
                        image_url=resized_img["url"], s3_prefix=s3_prefix, num_samples=1
                    )

                    for final_result in final_results:
                        results.append(
                            ImageResponse(
                                image_url=final_result.image_url,
                                image_idx=resized_img["idx"],
                                model="flux+pixelcut",
                                prompt=f"Transparent PNG resized to {target_width}x{target_height}",
                            )
                        )

                    logger.info(
                        f"투명 PNG 리사이즈 완료 (idx: {resized_img['idx']}) - " f"크기: {target_width}x{target_height}"
                    )

                except Exception as e:
                    logger.error(f"배경 제거 실패: {e}", exc_info=True)
                    # 배경 제거 실패 시 리사이즈된 이미지라도 반환
                    results.append(
                        ImageResponse(
                            image_url=resized_img["url"],
                            image_idx=resized_img["idx"],
                            model="flux",
                            prompt=f"Resized to {target_width}x{target_height} (background removal failed)",
                        )
                    )

        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in flux_resize_image: {str(e)}", exc_info=True)
        raise ServerError(f"이미지 리사이즈 실패: {str(e)}")


async def _flux_resize_standard_image(
    image_url: str,
    target_width: int,
    target_height: int,
    s3_prefix: Optional[str] = "generative/tmp",
    num_samples: int = 1,
) -> List[dict]:
    """Flux 기반 이미지 리사이즈

    Args:
        image_url: 리사이즈할 이미지 URL
        target_width: 목표 너비
        target_height: 목표 높이
        s3_prefix: S3 저장 경로
        num_samples: 생성 개수

    Returns:
        생성된 이미지 정보 딕셔너리 리스트 (url, idx 포함)
    """
    if target_width <= 0 or target_height <= 0:
        logger.error(f"Invalid target dimensions: {target_width}x{target_height}")
        raise ClientError("이미지 크기는 양수여야 합니다")

    try:
        # 1. 사용자 요청 크기를 Flux가 지원하는 aspect ratio로 근사
        target_aspect_ratio = target_width / target_height
        closest_ratio_str = _get_closest_aspect_ratio(target_aspect_ratio)
        logger.info(
            f"Target size: {target_width}x{target_height}, "
            f"closest supported ratio: {closest_ratio_str} "
            f"(requested ratio: {target_aspect_ratio:.3f})"
        )

        # 2. Flux 리사이즈 프롬프트 생성
        flux_resize_prompt = _generate_resize_prompt(target_width, target_height, closest_ratio_str)

        # 3. S3 리소스 초기화 및 기존 파일 개수 확인
        s3_resource = boto3.resource("s3")
        bucket_name = get_config().S3_BUCKET
        existing_file_count = get_s3_file_count(s3_prefix)

        results = []
        for i in range(num_samples):
            image_idx = existing_file_count + i + 1

            # 4. Flux API 호출
            generated_image_url = await _call_flux_resize_api(image_url, flux_resize_prompt, closest_ratio_str)

            # 5. 생성된 이미지를 다운로드 및 PIL로 정확한 크기로 후처리
            final_image_buffer = await _postprocess_resized_image(generated_image_url, target_width, target_height)

            # 6. S3에 업로드
            s3_url = await upload_image_to_s3_from_bytes(
                image_bytes=final_image_buffer.getvalue(),
                s3_prefix=s3_prefix,
                file_index=image_idx,
                provider_name="flux_resized",
                output_format="png",
                s3_resource=s3_resource,
            )

            results.append({"url": s3_url, "idx": image_idx})
            logger.info(f"Resized image {image_idx} uploaded successfully: {s3_url}")

        logger.info(f"Flux resize completed: {len(results)} images generated")
        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in flux_resize_image: {str(e)}", exc_info=True)
        raise ServerError(f"이미지 리사이즈 실패: {str(e)}")


def _get_closest_aspect_ratio(target_ratio: float) -> str:
    """사용자 요청 비율에 가장 가까운 Flux 지원 비율 찾기"""
    supported_ratios = {
        "1:1": 1.0,
        "16:9": 16 / 9,
        "9:16": 9 / 16,
        "4:3": 4 / 3,
        "3:4": 3 / 4,
        "3:2": 3 / 2,
        "2:3": 2 / 3,
        "4:5": 4 / 5,
        "5:4": 5 / 4,
        "21:9": 21 / 9,
        "9:21": 9 / 21,
        "2:1": 2.0,
        "1:2": 0.5,
    }

    closest_ratio = min(supported_ratios.keys(), key=lambda r: abs(supported_ratios[r] - target_ratio))
    return closest_ratio


def _generate_resize_prompt(target_width: int, target_height: int, aspect_ratio: str) -> str:
    """리사이즈용 프롬프트 생성 (배경 확장 방식)"""
    return f"""Your task is to resize the image while preserving the original image's content.
The final desired dimensions are {target_width}x{target_height}px.
Use aspect ratio {aspect_ratio} as a guide for composition.
Focus on high quality and preserving details and text.
Instead of simply cropping the image at a fixed ratio, imagine and extend the background so that the resized image retains as much of the original content as possible.
Fill in the extra space naturally to preserve the context and composition.
The image must retain the original image's content strictly."""


async def _call_flux_resize_api(image_url: str, prompt: str, aspect_ratio: str) -> str:
    """Flux kontext-max API 호출하여 리사이즈"""
    try:
        input_params = {"prompt": prompt, "input_image": image_url, "aspect_ratio": aspect_ratio}

        logger.info("Calling Flux kontext-max API for resize")
        result = replicate.run("black-forest-labs/flux-kontext-max", input=input_params)

        # 결과 URL 추출
        if hasattr(result, "url"):
            return str(result.url)
        elif isinstance(result, str):
            return result
        else:
            return str(result)

    except Exception as e:
        error_msg = str(e)
        logger.error(f"Flux kontext-max API call failed: {error_msg}")

        if "Invalid token" in error_msg or "Unauthorized" in error_msg:
            raise ServerError("Replicate API 인증 실패")
        elif "rate limit" in error_msg.lower():
            raise ServerError("Replicate API 요청 한도 초과")
        elif "timeout" in error_msg.lower():
            raise ServerError("Replicate API 타임아웃")
        else:
            raise ServerError(f"Flux API 호출 실패: {error_msg}")


async def _postprocess_resized_image(generated_image_url: str, target_width: int, target_height: int) -> BytesIO:
    """생성된 이미지를 PIL로 정확한 크기로 후처리"""
    try:
        # 이미지 다운로드
        response = requests.get(generated_image_url, timeout=30)
        response.raise_for_status()

        # PIL로 이미지 열기
        pil_image = Image.open(BytesIO(response.content))

        # 이미지 모드 변환 (알파 채널 처리)
        if pil_image.mode in ("RGBA", "LA") or (pil_image.mode == "P" and "transparency" in pil_image.info):
            pil_image = pil_image.convert("RGBA")
        else:
            pil_image = pil_image.convert("RGB")

        # 정확한 픽셀 크기로 리사이즈
        resized_pil_image = pil_image.resize((target_width, target_height), Image.Resampling.LANCZOS)

        # 버퍼에 저장
        buffer = BytesIO()
        if pil_image.mode == "RGBA":
            resized_pil_image.save(buffer, format="PNG")
        else:
            resized_pil_image.save(buffer, format="PNG")
        buffer.seek(0)

        logger.info(f"Image post-processed to exact size: {target_width}x{target_height}")
        return buffer

    except Exception as e:
        logger.error(f"Failed to post-process resized image: {str(e)}")
        raise ServerError(f"이미지 후처리 실패: {str(e)}")


def _validate_aspect_ratio(aspect_ratio: str) -> None:
    """Flux가 지원하는 aspect_ratio 검증"""

    # 지원하는 비율 목록
    supported_ratios = ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "4:5", "5:4", "21:9", "9:21", "2:1", "1:2"]

    # None이거나 지원하는 비율이면 통과
    if aspect_ratio is None or aspect_ratio in supported_ratios:
        logger.info(f"Valid aspect ratio for Flux: {aspect_ratio}")
        return

    # 지원하지 않는 비율은 오류 발생
    logger.error(f"Unsupported aspect ratio for Flux: {aspect_ratio}")
    raise ClientError(f"Flux는 다음 비율만 지원합니다: {', '.join(supported_ratios)}. " f"입력된 비율: {aspect_ratio}")


async def _construct_input(
    prompt: str,
    ref_image_url: Optional[str],
    output_format: str,
    aspect_ratio: str,
    chat_context: Optional[str] = None,
    prompt_upscaling: bool = False,
) -> dict:
    """API 입력 파라미터 구성"""

    # 프롬프트 증강
    enhancement_result = await enhance_prompt(
        prompt=prompt, chat_context=chat_context, ref_image_url=ref_image_url, provider="flux"
    )

    enhanced_prompt = enhancement_result["enhanced_prompt"]

    # 필수 파라미터 추가
    input_params = {
        "prompt": enhanced_prompt,
        "output_format": output_format,
        "output_quality": 100,
    }

    # aspect_ratio가 None이 아닐 때만 추가
    if aspect_ratio is not None:
        input_params["aspect_ratio"] = aspect_ratio

    # Flux 내부 프롬프트 증강 파라미터
    input_params["prompt_upscaling"] = prompt_upscaling
    logger.info(f"Flux prompt_upscaling set to: {prompt_upscaling}")

    if ref_image_url:
        # URI 형식 및 파일 형식 검증
        validated_url = _validate_image_url(ref_image_url)
        input_params["input_image"] = validated_url
        logger.info(f"Reference image validated and included: {validated_url}")

    return input_params


def _validate_image_url(url: str) -> str:
    """참조 이미지 URL 형식 및 파일 형식 검증"""
    try:
        # URL 형식 검증
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            logger.error(f"Invalid URL format: {url}")
            raise ClientError("참조 이미지 URL이 올바르지 않습니다")

        # 지원하는 파일 확장자 확인
        supported_extensions = [".jpg", ".jpeg", ".png", ".gif", ".webp"]
        url_lower = url.lower()

        # URL에서 파일 확장자 추출
        path_part = parsed.path.lower()
        if "?" in url_lower:
            path_part = url_lower.split("?")[0]

        is_supported = any(path_part.endswith(ext) for ext in supported_extensions)

        if not is_supported:
            logger.error(f"Unsupported image format in URL: {url}")
            raise ClientError("지원하지 않는 이미지 형식입니다 (지원: JPEG, PNG, GIF, WebP)")

        logger.info(f"Image URL validation passed: {url}")
        return url.strip()

    except ClientError:
        raise
    except Exception as e:
        logger.error(f"Error validating image URL: {str(e)}")
        raise ClientError("참조 이미지 URL 검증 중 오류가 발생했습니다")


async def _call_flux_api(model: str, input_params: dict) -> str:
    """Replicate flux 모델 API 호출 및 에러 처리"""
    try:
        logger.info(f"Calling Replicate Flux API with model: {model}")

        # 모델 레퍼런스 매핑
        model_mapping = {
            "flux-dev": "black-forest-labs/flux-dev",
            "flux-schnell": "black-forest-labs/flux-schnell",
            "flux-pro": "black-forest-labs/flux-pro",
            "flux-kontext-max": "black-forest-labs/flux-kontext-max",
        }

        model_ref = model_mapping.get(model, f"black-forest-labs/{model}")

        # Replicate API 호출
        result = replicate.run(ref=model_ref, input=input_params)

        # 결과 검증
        if not result:
            raise ValueError("Empty response from Replicate API")

        # 리스트 형식 응답 파싱
        if isinstance(result, list):
            if len(result) == 0:
                raise ValueError("Empty list response from Replicate API")
            # 첫 번째 요소 추출
            result = result[0]
            logger.info(f"Extracted first element from list response")

        # FileOutput 객체를 문자열 URL로 변환
        if hasattr(result, "url"):
            url = str(result.url)
            logger.info(f"Extracted URL from FileOutput: {url[:80]}...")
            return url
        elif isinstance(result, str):
            logger.info(f"Result is already a string URL: {result[:80]}...")
            return result
        else:
            # FileOutput 객체는 str()로 변환 시 URL 문자열 반환
            url = str(result)
            logger.info(f"Converted FileOutput to string: {url[:80]}...")
            return url

    except Exception as e:
        # 에러 유형별 적절한 메시지 매핑
        logger.error(f"Replicate flux API call failed: {str(e)}")
        raise ServerError(f"Flux API 호출 실패: {str(e)}")
