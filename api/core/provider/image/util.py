"""이미지 생성 프로바이더 공통 유틸리티"""

import uuid
from io import BytesIO
from pathlib import Path
from typing import Optional

import boto3
import requests
from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image
from pydantic import BaseModel, Field

from api.common.config.setting import get_config
from api.common.util.logger import setup_logger
from api.core.provider.chat import chat_completion

logger = setup_logger(__name__)

# Jinja2 템플릿 환경 초기화
TEMPLATE_DIR = Path(__file__).parent / "templates"
jinja_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)


def get_s3_file_count(s3_prefix: str) -> int:
    """S3 디렉토리에 저장된 파일 개수 반환"""
    s3_client = boto3.client("s3")
    bucket_name = get_config().S3_BUCKET

    try:
        response = s3_client.list_objects_v2(Bucket=bucket_name, Prefix=s3_prefix)
        existing_file_count = response.get("KeyCount", 0)
        logger.info(f"S3 directory {s3_prefix} has {existing_file_count} files.")
        return existing_file_count
    except Exception as e:
        logger.warning(f"Error occurred while checking existing file count in S3: {e}")
        return 0


class PromptEnhancementResult(BaseModel):
    """프롬프트 증강 결과 스키마"""

    needs_enhancement: bool = Field(description="프롬프트 증강이 필요한지 여부")
    reason: str = Field(description="증강 필요 여부에 대한 간단한 이유 (최대 15단어)")
    enhanced_prompt: str = Field(description="증강된 영어 프롬프트 또는 증강이 불필요한 경우 원본")


async def enhance_prompt(
    prompt: str,
    chat_context: Optional[str] = None,
    ref_image_url: Optional[str] = None,
    provider: str = "flux",
) -> dict:
    """프롬프트 평가 및 조건부 증강 (Jinja2 템플릿 기반)

    Args:
        prompt: 원본 사용자 프롬프트
        chat_context: 대화 기록 요약
        ref_image_url: 참조 이미지 URL (있으면 수정 작업으로 판단)
        provider: 이미지 생성 프로바이더

    Returns:
        {
            "enhanced_prompt": str,  # 최종 프롬프트 (증강 또는 원본)
            "original_prompt": str,
            "was_enhanced": bool,
            "enhancement_reason": str
        }
    """
    try:
        # Task type 결정
        task_type = "image-to-image editing" if ref_image_url else "text-to-image generation"

        # Jinja2 템플릿 렌더링
        template = jinja_env.get_template("prompt_enhancement.j2")
        evaluation_prompt = template.render(
            prompt=prompt,
            chat_context=chat_context,
            ref_image_url=ref_image_url,
            task_type=task_type,
            provider=provider,
        )

        logger.info(f"프롬프트 증강 평가 시작 - Provider: {provider}, Task: {task_type}")

        # LLM 호출로 평가 및 증강
        result = await chat_completion(
            user_message=evaluation_prompt,
            provider="openai",
            model="gpt-4o-mini",
            structured_output=PromptEnhancementResult,
        )

        if isinstance(result, dict):
            result = PromptEnhancementResult(**result)

        # 결과 구성
        enhanced_prompt_text = result.enhanced_prompt
        was_enhanced = result.needs_enhancement

        # 증강되지 않았으면 원본 프롬프트 사용
        if not was_enhanced or enhanced_prompt_text == prompt:
            enhanced_prompt_text = prompt
            was_enhanced = False

        logger.info(f"프롬프트 처리 완료 - Enhanced: {was_enhanced}, Reason: {result.reason}")

        if was_enhanced:
            logger.info(f"원본: [{prompt[:80]}...]")
            logger.info(f"증강: [{enhanced_prompt_text[:80]}...]")

        return {
            "enhanced_prompt": enhanced_prompt_text,
            "original_prompt": prompt,
            "was_enhanced": was_enhanced,
            "enhancement_reason": result.reason,
        }

    except Exception as e:
        logger.error(f"프롬프트 평가/증강 중 오류 발생: {e}", exc_info=True)
        # 오류 발생시 원본 프롬프트 사용
        return {
            "enhanced_prompt": prompt,
            "original_prompt": prompt,
            "was_enhanced": False,
            "enhancement_reason": f"error: {str(e)[:50]}",
        }


async def detect_transparency(
    image_url: str,
    alpha_threshold: int = 250,
    transparent_pixel_ratio_threshold: float = 0.01,
    edge_margin: int = 2,
) -> bool:
    """이미지 투명 영역 탐지
    alpha_threshold: 투명으로 간주할 알파값 임계값 (기본: 250, 250 미만을 투명으로 간주)
    transparent_pixel_ratio_threshold: 투명 픽셀 비율 임계값 (기본: 1%, 0.01)
    edge_margin: 안티앨리어싱 제외를 위한 가장자리 여백 픽셀 수 (기본: 2)
    """
    try:
        response = requests.get(image_url, timeout=30)
        response.raise_for_status()

        img = Image.open(BytesIO(response.content))

        # PNG가 아니면 투명도 없음
        if img.format != "PNG":
            logger.info(f"투명도 없음 - 포맷: {img.format}")
            return False

        # RGBA 또는 팔레트 모드를 RGBA로 변환
        if img.mode == "RGBA":
            img_rgba = img
        elif img.mode == "P" and "transparency" in img.info:
            img_rgba = img.convert("RGBA")
        else:
            logger.info(f"투명도 없음 - 모드: {img.mode}")
            return False

        # 알파 채널 추출
        alpha = img_rgba.getchannel("A")
        min_alpha, max_alpha = alpha.getextrema()

        # 모든 픽셀이 완전 불투명
        if min_alpha == 255:
            logger.info("투명도 없음 - 모든 픽셀 불투명 (alpha=255)")
            return False

        # 투명 픽셀이 없음
        if min_alpha >= alpha_threshold:
            logger.info(f"투명도 없음 - 최소 알파값: {min_alpha} >= {alpha_threshold}")
            return False

        # NumPy로 투명 픽셀 비율 계산
        import numpy as np

        alpha_array = np.array(alpha)
        height, width = alpha_array.shape

        # 가장자리 제외 (안티앨리어싱 노이즈 제거)
        if edge_margin > 0 and height > edge_margin * 2 and width > edge_margin * 2:
            inner_alpha = alpha_array[edge_margin:-edge_margin, edge_margin:-edge_margin]
        else:
            inner_alpha = alpha_array

        # 투명 픽셀 비율 계산
        transparent_pixels = np.sum(inner_alpha < alpha_threshold)
        total_pixels = inner_alpha.size
        transparent_ratio = transparent_pixels / total_pixels if total_pixels > 0 else 0

        has_transparency = transparent_ratio >= transparent_pixel_ratio_threshold

        logger.info(
            f"투명도 {'감지' if has_transparency else '없음'} - "
            f"알파 범위: {min_alpha}-{max_alpha}, "
            f"투명 픽셀 비율: {transparent_ratio*100:.2f}% "
            f"(임계값: {transparent_pixel_ratio_threshold*100:.1f}%)"
        )

        return has_transparency

    except Exception as e:
        logger.warning(f"투명도 탐지 실패: {e}")
        return False  # 에러 시 안전하게 False 반환


async def add_temporary_background(image_url: str, s3_prefix: str, background_type: str = "gray") -> str:
    """투명 PNG에 임시 배경 추가"""
    try:
        # 이미지 다운로드
        response = requests.get(image_url, timeout=30)
        response.raise_for_status()

        original_img = Image.open(BytesIO(response.content))

        # RGBA 모드로 변환
        if original_img.mode != "RGBA":
            original_img = original_img.convert("RGBA")

        # 배경 생성
        if background_type == "white":
            background = Image.new("RGB", original_img.size, (255, 255, 255))
            logger.info("흰색 배경 추가")
        elif background_type == "gradient":
            background = Image.new("RGB", original_img.size, (128, 128, 128))
            logger.info("Gradient 배경 추가")
        else:  # gray (default)
            background = Image.new("RGB", original_img.size, (128, 128, 128))
            logger.info("회색 배경 추가")

        # 알파 채널 마스크로 합성
        background.paste(original_img, mask=original_img.split()[3])

        # S3 업로드
        buffer = BytesIO()
        background.save(buffer, format="PNG")
        buffer.seek(0)

        s3_resource = boto3.resource("s3")
        bucket_name = get_config().S3_BUCKET
        temp_key = f"{s3_prefix}/temp_bg_{uuid.uuid4()}.png"

        s3_resource.Object(bucket_name, temp_key).put(Body=buffer.getvalue(), ContentType="image/png")
        s3_resource.ObjectAcl(bucket_name, temp_key).put(ACL="public-read")

        s3_url = f"https://{bucket_name}.s3.amazonaws.com/{temp_key}"
        logger.info(f"임시 배경이 추가된 이미지 업로드 완료: {s3_url}")

        return s3_url

    except Exception as e:
        logger.error(f"임시 배경 추가 실패: {e}", exc_info=True)
        raise


async def upload_image_to_s3_from_url(
    image_url: str,
    s3_prefix: str,
    file_index: int,
    provider_name: str,
    output_format: str = "png",
    s3_resource=None,
    timeout: int = 30,
) -> str:
    """URL에서 이미지를 다운로드하여 S3에 업로드"""
    try:
        # 이미지 다운로드
        response = requests.get(image_url, timeout=timeout)
        response.raise_for_status()

        # S3에 업로드
        return await upload_image_to_s3_from_bytes(
            image_bytes=response.content,
            s3_prefix=s3_prefix,
            file_index=file_index,
            provider_name=provider_name,
            output_format=output_format,
            s3_resource=s3_resource,
        )

    except Exception as e:
        logger.error(f"Error downloading/uploading image from URL: {str(e)}")
        # 실패 시 원본 URL 반환
        return image_url


async def upload_image_to_s3_from_bytes(
    image_bytes: bytes,
    s3_prefix: str,
    file_index: int,
    provider_name: str,
    output_format: str = "png",
    s3_resource=None,
) -> str:
    """바이트 데이터를 S3에 업로드"""
    try:
        # S3 리소스 초기화
        if s3_resource is None:
            s3_resource = boto3.resource("s3")

        bucket_name = get_config().S3_BUCKET

        # S3 키 생성
        file_uuid = str(uuid.uuid4())
        file_key = f"{s3_prefix}/{file_index}_{provider_name}_{file_uuid}.{output_format}"

        # 콘텐츠 타입 결정
        content_type_map = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "webp": "image/webp",
        }
        content_type = content_type_map.get(output_format.lower(), f"image/{output_format}")

        # S3 업로드
        s3_resource.Object(bucket_name, file_key).put(Body=image_bytes, ContentType=content_type)
        s3_resource.ObjectAcl(bucket_name, file_key).put(ACL="public-read")

        # S3 URL 반환
        s3_url = f"https://{bucket_name}.s3.amazonaws.com/{file_key}"
        logger.info(f"Image uploaded to S3 - Provider: {provider_name}, Index: {file_index}, URL: {s3_url}")

        return s3_url

    except Exception as e:
        logger.error(f"Error uploading image to S3: {str(e)}", exc_info=True)
        raise


async def download_and_convert_to_rgba(image_url: str) -> BytesIO:
    """URL에서 이미지를 다운로드하고 RGBA PNG로 변환"""
    try:
        # 이미지 다운로드
        response = requests.get(image_url, timeout=30)
        response.raise_for_status()

        # PIL로 이미지 열기
        img = Image.open(BytesIO(response.content))
        original_mode = img.mode

        # RGBA로 변환
        img_rgba = _convert_image_to_rgba(img)

        # PNG 형식으로 BytesIO에 저장
        buffer = BytesIO()
        img_rgba.save(buffer, format="PNG")
        buffer.seek(0)
        buffer.name = "image.png"  # MIME 타입 인식용

        logger.info(f"Downloaded and converted to RGBA - URL: {image_url[:50]}..., {original_mode} → RGBA")

        return buffer

    except Exception as e:
        logger.error(f"Failed to download and convert image to RGBA: {e}", exc_info=True)
        raise


def _convert_image_to_rgba(image: Image.Image) -> Image.Image:
    """이미지를 RGBA 형식으로 변환
    - OpenAI edit API와 같이 RGBA 형식을 요구하는 API를 위한 변환 함수"""
    if image.mode == "RGBA":
        # 이미 RGBA인 경우 그대로 반환
        return image
    elif image.mode == "RGB":
        # RGB는 직접 RGBA로 변환
        logger.info(f"Converting image from RGB to RGBA")
        return image.convert("RGBA")
    elif image.mode == "P":
        # 팔레트 모드는 먼저 RGBA로 변환 시도
        if "transparency" in image.info:
            logger.info(f"Converting image from P (with transparency) to RGBA")
            return image.convert("RGBA")
        else:
            # 투명도가 없는 팔레트는 RGB 거쳐서 RGBA로
            logger.info(f"Converting image from P to RGB to RGBA")
            return image.convert("RGB").convert("RGBA")
    elif image.mode == "L" or image.mode == "LA":
        # 그레이스케일은 RGBA로 직접 변환
        logger.info(f"Converting image from {image.mode} to RGBA")
        return image.convert("RGBA")
    else:
        # 기타 모드는 RGB를 거쳐 RGBA로 변환
        logger.info(f"Converting image from {image.mode} to RGB to RGBA")
        return image.convert("RGB").convert("RGBA")
