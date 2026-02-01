"""OpenAI 이미지 생성 프로바이더"""

import base64
from io import BytesIO
from typing import List, Optional

import boto3
import openai
import requests
from PIL import Image

from api.common.config.setting import get_common_key
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger
from api.core.provider.image.util import (
    download_and_convert_to_rgba,
    enhance_prompt,
    get_s3_file_count,
    upload_image_to_s3_from_bytes,
)

logger = setup_logger(__name__)


async def openai_image_generation(
    prompt: str,
    ref_image_url: Optional[str] = None,
    output_format: str = "png",
    aspect_ratio: str = "1:1",
    model: str = "gpt-image-1",
    s3_prefix: Optional[str] = None,
    num_samples: int = 1,
    **kwargs,
) -> List[dict]:
    """OpenAI 모델을 사용한 이미지 생성
    Reference: https://platform.openai.com/docs/guides/image-generation?image-generation-model=gpt-image-1

    Args:
        prompt: 이미지 생성 프롬프트
        ref_image_url: 참조 이미지 URL (OpenAI는 지원하지 않음)
        output_format: 출력 형식 (png, jpeg, webp)
        aspect_ratio: 출력 비율 (1:1, 3:2, 2:3, auto)
        model: 이미지 모델명 (기본: gpt-image-1)
        s3_prefix: S3 저장 경로
        num_samples: 생성할 이미지 개수

    Returns:
        생성된 이미지 정보 딕셔너리 리스트 (url, idx 포함)
    """
    try:
        logger.info(f"Starting OpenAI generation with prompt length: {len(prompt)}, samples: {num_samples}")

        # 참조 이미지 유무에 따라 다른 API 사용
        if ref_image_url:
            logger.info(f"Reference image provided, will use edit API: {ref_image_url[:50]}...")

        # OpenAI 클라이언트 설정
        client = _get_openai_client()

        # aspect_ratio 검증
        _validate_aspect_ratio(aspect_ratio)

        # 품질 설정
        quality = kwargs.get("quality", "high")

        results = []
        s3_resource = None

        # S3 설정이 있으면 초기화 및 기존 파일 개수 확인
        existing_file_count = 0
        if s3_prefix:
            s3_resource = boto3.resource("s3")
            existing_file_count = get_s3_file_count(s3_prefix)

        # chat_context 추출
        chat_context = kwargs.get("chat_context")

        # 각 샘플 생성
        for i in range(num_samples):
            # 이미지 인덱스 계산
            image_idx = existing_file_count + i + 1
            logger.info(f"Generating image {i+1}/{num_samples}")

            # 입력 파라미터 구성 (프롬프트 증강 포함)
            input_params = await _construct_input(
                prompt, ref_image_url, output_format, aspect_ratio, quality, chat_context
            )

            # OpenAI API 호출
            image_url = await _call_openai_api(client, model, input_params)

            # S3 업로드 처리
            if s3_prefix and s3_resource:
                # Data URL에서 base64 데이터 추출 후 업로드
                if image_url.startswith("data:"):
                    # data:image/png;base64,xxxxx 형식에서 base64 부분 추출
                    base64_data = image_url.split(",")[1]
                    image_bytes = base64.b64decode(base64_data)

                    final_url = await upload_image_to_s3_from_bytes(
                        image_bytes=image_bytes,
                        s3_prefix=s3_prefix,
                        file_index=image_idx,
                        provider_name="openai",
                        output_format=output_format,
                        s3_resource=s3_resource,
                    )
                else:
                    # URL인 경우 그대로 사용
                    final_url = image_url
            else:
                final_url = image_url

            results.append({"url": final_url, "idx": image_idx})

        logger.info(f"OpenAI image generation completed successfully, generated {len(results)} images")
        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in OpenAI generation: {str(e)}", exc_info=True)
        raise ServerError("Failed to generate image with OpenAI model")


def _get_openai_client():
    """OpenAI 클라이언트 생성"""
    logger.info("Initializing OpenAI client with API key")

    # common_key에서 API 키 가져오기
    api_key = get_common_key()["OPENAI_API_KEY"]

    # OpenAI 클라이언트 생성
    client = openai.OpenAI(api_key=api_key)

    logger.info("OpenAI client initialized successfully")
    return client


def _validate_aspect_ratio(aspect_ratio: str) -> None:
    """OpenAI가 지원하는 aspect_ratio 검증"""

    # 지원하는 비율 목록
    supported_ratios = ["1:1", "3:2", "2:3", "auto"]

    # None이거나 지원하는 비율이면 통과
    if aspect_ratio is None or aspect_ratio in supported_ratios:
        logger.info(f"Valid aspect ratio for OpenAI: {aspect_ratio}")
        return

    # 지원하지 않는 비율은 오류 발생
    logger.error(f"Unsupported aspect ratio for OpenAI: {aspect_ratio}")
    raise ClientError(
        f"OpenAI gpt-image-1은(는) 다음 비율만 지원합니다: {', '.join(supported_ratios)}. "
        f"입력된 비율: {aspect_ratio}"
    )


async def _construct_input(
    prompt: str,
    ref_image_url: Optional[str],
    output_format: str,
    aspect_ratio: str,
    quality: str,
    chat_context: Optional[str] = None,
) -> dict:
    """API 입력 파라미터 준비 (프롬프트 증강 포함)"""

    # 프롬프트 증강
    enhancement_result = await enhance_prompt(
        prompt=prompt, chat_context=chat_context, ref_image_url=ref_image_url, provider="openai"
    )

    enhanced_prompt = enhancement_result["enhanced_prompt"]

    # 비율을 크기로 매핑
    size_mapping = {
        "1:1": "1024x1024",
        "3:2": "1536x1024",
        "2:3": "1024x1536",
        "auto": "auto",
        None: "1024x1024",  # 기본값
    }

    # 기본 파라미터 구성
    input_params = {
        "prompt": enhanced_prompt,
        "size": size_mapping.get(aspect_ratio, "1024x1024"),
        "quality": quality,
        "output_format": output_format,
        "n": 1,
    }

    # 참조 이미지가 있으면 다운로드하여 RGBA로 변환 (OpenAI 요구사항)
    if ref_image_url:
        try:
            # 유틸 함수 사용: 다운로드 + RGBA 변환
            buffer = await download_and_convert_to_rgba(ref_image_url)
            input_params["ref_image_bytes"] = buffer

            logger.info("Reference image prepared for OpenAI edit API")
        except Exception as e:
            logger.error(f"Failed to download reference image: {e}")
            # 참조 이미지 다운로드 실패 시 일반 생성으로 폴백
            logger.warning("Falling back to generation without reference image")

    return input_params


async def _call_openai_api(client, model: str, input_params: dict) -> str:
    """OpenAI API 호출 및 에러 처리"""
    logger.info(f"Calling OpenAI API with model: {model}")

    try:
        # 참조 이미지 유무에 따라 다른 API 사용
        if "ref_image_bytes" in input_params:
            # images.edit API 사용 (참조 이미지가 있을 때)
            logger.info("Using images.edit API with reference image")

            api_params = {
                "image": input_params["ref_image_bytes"],  # BytesIO 객체 (RGBA PNG)
                "prompt": input_params["prompt"],
                "model": model,
                "n": input_params["n"],
                "size": input_params["size"],
            }

            response = client.images.edit(**api_params)
        else:
            # images.generate API 사용 (참조 이미지가 없을 때)
            logger.info("Using images.generate API without reference image")

            api_params = {
                "prompt": input_params["prompt"],
                "model": model,
                "n": input_params["n"],
                "size": input_params["size"],
                "quality": input_params.get("quality", "high"),
            }

            response = client.images.generate(**api_params)

        # 결과 검증
        if not response or not response.data:
            logger.error("Empty response from OpenAI API")
            raise ServerError("Empty response from OpenAI API")

        first_image = response.data[0]

        # base64 데이터를 먼저 시도, 없으면 URL로 대체
        if hasattr(first_image, "b64_json") and first_image.b64_json:
            logger.info("Using base64 data from API response")
            image_data_b64 = first_image.b64_json
            image = Image.open(BytesIO(base64.b64decode(image_data_b64)))
        elif hasattr(first_image, "url") and first_image.url:
            logger.info("Downloading image from URL")
            # URL에서 다운로드
            image_response = requests.get(first_image.url, timeout=30)
            image_response.raise_for_status()
            image = Image.open(BytesIO(image_response.content))
        else:
            logger.error("No image data found in API response")
            raise ServerError("No image data found in API response")

        # 이미지 데이터 처리 및 변환
        data_url = _process_image_data(image, input_params["output_format"])
        return data_url

    except openai.BadRequestError as e:
        logger.error(f"OpenAI API bad request: {str(e)}")
        raise ClientError(f"잘못된 요청입니다: {str(e)}")
    except openai.AuthenticationError as e:
        logger.error(f"OpenAI API authentication error: {str(e)}")
        raise ServerError("OpenAI API 인증 실패")
    except openai.RateLimitError as e:
        logger.error(f"OpenAI API rate limit error: {str(e)}")
        raise ServerError("OpenAI API 요청 한도 초과")
    except Exception as e:
        logger.error(f"OpenAI API call failed: {str(e)}")
        raise ServerError(f"OpenAI API 호출 실패: {str(e)}")


def _process_image_data(image: Image.Image, output_format: str) -> str:
    """이미지 데이터 처리 및 포맷 변환

    Args:
        image: PIL Image 객체
        output_format: 출력 형식

    Returns:
        base64 인코딩된 data URL
    """
    # 지정된 형식으로 변환
    buffer = BytesIO()
    save_format = output_format.upper()
    if save_format == "JPG":
        save_format = "JPEG"

    # PNG와 WebP는 투명 배경 지원
    if save_format in ["PNG", "WEBP"] and image.mode == "RGBA":
        image.save(buffer, format=save_format, quality=95)
    else:
        # JPEG는 RGBA 미지원, RGB로 변환
        if save_format == "JPEG" and image.mode == "RGBA":
            rgb_image = Image.new("RGB", image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3] if len(image.split()) == 4 else None)
            image = rgb_image
        image.save(buffer, format=save_format, quality=95)

    buffer.seek(0)

    # base64로 인코딩하고 데이터 URL 생성
    final_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    data_url = f"data:image/{output_format};base64,{final_b64}"

    logger.info(f"Generated image converted to {output_format} format")
    return data_url
