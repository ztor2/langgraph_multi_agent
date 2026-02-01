"""Google Gemini 이미지 생성 프로바이더"""

import base64
from io import BytesIO
from typing import List, Optional

import boto3
import requests
from google import genai
from PIL import Image

from api.common.config.setting import get_common_key
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger
from api.core.provider.image.util import enhance_prompt, get_s3_file_count, upload_image_to_s3_from_bytes

logger = setup_logger(__name__)


async def google_image_generation(
    prompt: str,
    ref_image_url: Optional[str] = None,
    output_format: str = "png",
    aspect_ratio: str = "1:1",
    model: str = "gemini-3-pro-image-preview",
    s3_prefix: Optional[str] = None,
    num_samples: int = 1,
    **kwargs,
) -> List[dict]:
    """Google Gemini 모델을 사용한 이미지 생성

    Note: Gemini는 텍스트-이미지 생성 모델이며, 프롬프트 기반으로 이미지를 생성합니다.

    Args:
        prompt: 이미지 생성 프롬프트
        ref_image_url: 참조 이미지 URL (선택사항)
        output_format: 출력 형식
        aspect_ratio: 이미지 비율 (Gemini는 현재 1:1만 지원)
        model: 모델명
        s3_prefix: S3 저장 경로
        num_samples: 생성할 이미지 개수

    Returns:
        생성된 이미지 정보 딕셔너리 리스트 (url, idx 포함)
    """

    try:
        logger.info(f"Starting Google generation with prompt length: {len(prompt)}, samples: {num_samples}")

        # aspect_ratio 검증
        _validate_aspect_ratio(aspect_ratio)

        # Google 클라이언트 설정
        client = _get_google_client()

        # 이미지 생성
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
            # 이미지 인덱스 계산
            image_idx = existing_file_count + i + 1
            # 콘텐츠 구성 (프롬프트 증강 + 참조 이미지)
            contents = await _construct_input(prompt, ref_image_url, chat_context)

            # Google API 호출
            image_data = await _call_google_api(client, model, contents, output_format)

            # S3 업로드 처리
            if s3_prefix and s3_resource:
                # data URL에서 base64 데이터 추출
                if image_data.startswith("data:image/"):
                    header, encoded = image_data.split(",", 1)
                    image_bytes = base64.b64decode(encoded)

                    # 공통 S3 업로드 함수 사용
                    try:
                        final_url = await upload_image_to_s3_from_bytes(
                            image_bytes=image_bytes,
                            s3_prefix=s3_prefix,
                            file_index=image_idx,
                            provider_name="google_gemini",
                            output_format=output_format,
                            s3_resource=s3_resource,
                        )
                    except Exception as e:
                        # Google 특유의 base64 fallback 유지
                        logger.warning(f"S3 upload failed, using base64 fallback: {e}")
                        final_url = image_data  # 원본 data URL 반환
                    results.append({"url": final_url, "idx": image_idx})
                else:
                    results.append({"url": image_data, "idx": image_idx})
            else:
                results.append({"url": image_data, "idx": image_idx})

        logger.info(f"Google image generation completed successfully, generated {len(results)} images")
        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in Google Gemini generation: {str(e)}", exc_info=True)
        raise ServerError(f"Failed to generate image with Google Gemini model: {str(e)}")


def _validate_aspect_ratio(aspect_ratio: str) -> None:
    """Google이 지원하는 aspect_ratio 검증"""

    # 지원하는 비율 목록 (현재 1:1만 지원)
    supported_ratios = ["1:1"]

    # None이거나 지원하는 비율이면 통과
    if aspect_ratio is None or aspect_ratio in supported_ratios:
        logger.info(f"Valid aspect ratio for Google: {aspect_ratio}")
        return

    # 지원하지 않는 비율은 오류 발생
    logger.error(f"Unsupported aspect ratio for Google: {aspect_ratio}")
    raise ClientError(
        f"Google Gemini는 현재 다음 비율만 지원합니다: {', '.join(supported_ratios)}. " f"입력된 비율: {aspect_ratio}"
    )


def _get_google_client():
    """Google AI Client 생성"""
    logger.info("Initializing Google AI client")

    try:
        # common_key에서 API 키 가져오기
        api_key = get_common_key().get("GOOGLE_GEMINI_API_KEY")
        if not api_key:
            raise KeyError("GOOGLE_GEMINI_API_KEY not found")

        # API 키로 클라이언트 생성
        client = genai.Client(api_key=api_key)

        logger.info("Google AI client initialized successfully")
        return client
    except Exception as e:
        logger.error(f"Failed to initialize Google AI client: {str(e)}")
        raise ServerError(f"Google AI 클라이언트 초기화 실패: {str(e)}")


async def _construct_input(prompt: str, ref_image_url: Optional[str] = None, chat_context: Optional[str] = None):
    """API 입력 파라미터 구성"""

    # 프롬프트 증강
    enhancement_result = await enhance_prompt(
        prompt=prompt, chat_context=chat_context, ref_image_url=ref_image_url, provider="google"
    )

    enhanced_prompt = enhancement_result["enhanced_prompt"]

    contents = [enhanced_prompt]

    if ref_image_url:
        logger.info("Processing reference image for inclusion")
        try:
            # URL에서 이미지 다운로드
            response = requests.get(ref_image_url, timeout=30)
            response.raise_for_status()

            # PIL Image 객체로 변환
            image = Image.open(BytesIO(response.content))

            # 이미지 크기 최적화 (필요시)
            max_size = (1024, 1024)
            if image.size[0] > max_size[0] or image.size[1] > max_size[1]:
                image.thumbnail(max_size, Image.Resampling.LANCZOS)
                logger.info(f"Resized reference image to {image.size}")

            contents.append(image)
            logger.info("Reference image included in request")

        except Exception as e:
            logger.warning(f"Failed to process reference image: {str(e)}")
            # 참조 이미지 처리 실패시 프롬프트만으로 진행

    return contents


async def _call_google_api(client, model: str, contents: list, output_format: str) -> str:
    """Google API 호출 및 에러 처리"""
    logger.info(f"Calling Google API with model: {model}")

    try:
        # 이미지 생성 요청
        response = client.models.generate_content(
            model=model,
            contents=contents,
        )

        # 결과 검증
        if not response or not response.candidates:
            logger.error("Empty response from Google Gemini API")
            raise ServerError("Empty response from Google Gemini API")

        # 첫 번째 후보에서 이미지 추출
        candidate = response.candidates[0]

        # 이미지 생성 결과 처리
        for part in candidate.content.parts:
            if hasattr(part, "inline_data") and part.inline_data is not None:
                logger.info("Processing generated image from inline data")

                # BytesIO로 이미지 데이터 처리
                image = Image.open(BytesIO(part.inline_data.data))

                # 지정된 포맷으로 변환
                img_byte_arr = BytesIO()
                save_format = output_format.upper()
                if save_format == "JPG":
                    save_format = "JPEG"

                # JPEG는 RGBA 미지원, RGB로 변환
                if save_format == "JPEG" and image.mode == "RGBA":
                    rgb_image = Image.new("RGB", image.size, (255, 255, 255))
                    rgb_image.paste(image, mask=image.split()[3] if len(image.split()) == 4 else None)
                    image = rgb_image

                image.save(img_byte_arr, format=save_format)
                img_byte_arr.seek(0)

                # base64로 인코딩하여 데이터 URL 생성
                image_data = base64.b64encode(img_byte_arr.getvalue()).decode("utf-8")
                data_url = f"data:image/{output_format};base64,{image_data}"

                logger.info(f"Generated image converted to {output_format} format")
                return data_url

            elif hasattr(part, "text") and part.text is not None:
                # 텍스트 응답은 로그로 기록
                logger.info(f"Text response from API: {part.text[:100]}...")

        # 이미지를 찾을 수 없는 경우 - 프롬프트만으로 이미지 생성 시도
        logger.warning("No image data found in response, may need to use image-specific prompt")

        # 이미지 생성을 명시적으로 요청하는 프롬프트로 재시도
        enhanced_prompt = f"Generate an image: {contents[0]}"
        logger.info(f"Retrying with enhanced prompt: {enhanced_prompt[:100]}...")

        # 기본 이미지 반환 (실패 시)
        raise ServerError("Gemini API가 이미지를 생성하지 못했습니다. 모델이 이미지 생성을 지원하는지 확인하세요.")

    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Gemini API call failed: {str(e)}")
        raise ServerError(f"Gemini API 호출 실패: {str(e)}")
