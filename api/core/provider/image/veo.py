"""Google Veo 비디오 생성 프로바이더

Note: Veo는 비디오 생성 모델이지만, 이미지 프로바이더 시스템과 통합하여 관리합니다.
"""

import os
import uuid
from typing import List, Literal, Optional

import boto3
import replicate
import requests

from api.common.config.setting import get_common_key, get_config
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)

# Replicate API 토큰 설정
if not os.environ.get("REPLICATE_API_TOKEN"):
    try:
        api_key = get_common_key()["REPLICATE_API_TOKEN"]
        os.environ["REPLICATE_API_TOKEN"] = api_key
        logger.info("Replicate API token loaded for Veo")
    except Exception as e:
        logger.warning(f"Failed to load Replicate API token: {e}")


async def veo_image_generation(
    prompt: str,
    ref_image_url: Optional[str] = None,
    output_format: str = "mp4",  # 비디오는 mp4 형식
    aspect_ratio: str = "16:9",
    model: str = "veo-preview",
    s3_prefix: Optional[str] = None,
    num_samples: int = 1,
    **kwargs,
) -> List[str]:
    """Google Veo 모델을 사용한 비디오 생성

    Note: 이 함수는 이미지가 아닌 비디오를 생성합니다.

    Args:
        prompt: 비디오 생성 프롬프트
        ref_image_url: 참조 이미지 URL (veo-2에서만 지원)
        output_format: 출력 형식 (mp4)
        aspect_ratio: 비디오 비율 (16:9, 9:16)
        model: 모델명 (veo-2, veo-3, veo-preview)
        s3_prefix: S3 저장 경로
        num_samples: 생성할 비디오 개수

    Returns:
        생성된 비디오 URL 리스트
    """
    try:
        logger.info(f"Starting Veo video generation with model: {model}, samples: {num_samples}")

        # aspect_ratio 검증
        if aspect_ratio not in ["16:9", "9:16", "1:1"]:
            logger.warning(f"Unsupported aspect ratio {aspect_ratio}, defaulting to 16:9")
            aspect_ratio = "16:9"

        results = []
        s3_resource = None

        # S3 설정이 있으면 초기화
        if s3_prefix:
            s3_resource = boto3.resource("s3")
        else:
            # 비디오는 기본적으로 S3 업로드 필요
            s3_resource = boto3.resource("s3")
            s3_prefix = "generative/videos"

        for i in range(num_samples):
            # 모델별로 다른 API 호출
            if model == "veo-2" and ref_image_url:
                video_url = await _call_veo2_api(prompt, ref_image_url, aspect_ratio, kwargs)
            elif model == "veo-3" or model == "veo-preview":
                video_url = await _call_veo3_api(prompt)
            else:
                video_url = await _call_veo3_api(prompt)  # 기본값

            # S3 업로드 처리
            final_url = await _upload_video_to_s3(video_url, s3_resource, s3_prefix, model, i)
            results.append(final_url)

        logger.info(f"Veo video generation completed successfully, generated {len(results)} videos")
        return results

    except ClientError:
        raise
    except ServerError:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in Veo generation: {str(e)}", exc_info=True)
        raise ServerError("Failed to generate video with Veo model")


async def _call_veo2_api(prompt: str, image_url: str, aspect_ratio: str, kwargs: dict) -> str:
    """Veo-2 API 호출 (이미지 기반 비디오 생성)"""
    try:
        logger.info("Calling Veo-2 API for image-to-video generation")

        # duration 파라미터 처리
        duration = kwargs.get("duration", 5)
        if duration not in [5, 6, 7, 8]:
            duration = 5

        input_params = {"prompt": prompt, "image": image_url, "duration": duration, "aspect_ratio": aspect_ratio}

        # Replicate API 호출
        output = replicate.run("google/veo-2", input=input_params)

        if not output:
            raise ValueError("Empty response from Veo-2 API")

        # URL 또는 FileOutput 처리
        if hasattr(output, "url"):
            return str(output.url)
        elif isinstance(output, str):
            return output
        else:
            return str(output)

    except Exception as e:
        logger.error(f"Veo-2 API call failed: {str(e)}")
        raise ServerError(f"Veo-2 API 호출 실패: {str(e)}")


async def _call_veo3_api(prompt: str) -> str:
    """Veo-3 API 호출 (텍스트 기반 비디오 생성)"""
    try:
        logger.info("Calling Veo-3 API for text-to-video generation")

        input_params = {"prompt": prompt}

        # Replicate API 호출
        output = replicate.run("google/veo-3", input=input_params)

        if not output:
            raise ValueError("Empty response from Veo-3 API")

        # URL 또는 FileOutput 처리
        if hasattr(output, "url"):
            return str(output.url)
        elif isinstance(output, str):
            return output
        else:
            return str(output)

    except Exception as e:
        logger.error(f"Veo-3 API call failed: {str(e)}")
        raise ServerError(f"Veo-3 API 호출 실패: {str(e)}")


async def _upload_video_to_s3(video_url: str, s3_resource, s3_prefix: str, model: str, index: int) -> str:
    """생성된 비디오를 S3에 업로드"""
    try:
        # 비디오 다운로드
        response = requests.get(video_url, timeout=120)  # 비디오는 더 긴 타임아웃 필요
        response.raise_for_status()

        # S3 키 생성
        video_uuid = str(uuid.uuid4())
        file_key = f"{s3_prefix}/{model}/video_{index}_{video_uuid}.mp4"

        # S3 업로드
        bucket_name = get_config().S3_BUCKET
        s3_resource.Object(bucket_name, file_key).put(Body=response.content, ContentType="video/mp4")
        s3_resource.ObjectAcl(bucket_name, file_key).put(ACL="public-read")

        # S3 URL 반환
        s3_url = f"https://{bucket_name}.s3.amazonaws.com/{file_key}"
        logger.info(f"Video uploaded to S3: {s3_url}")

        return s3_url

    except Exception as e:
        logger.error(f"Error uploading video to S3: {str(e)}")
        # 업로드 실패시 원본 URL 반환
        return video_url
