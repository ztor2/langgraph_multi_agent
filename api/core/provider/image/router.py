"""이미지 생성 프로바이더 라우터"""

from typing import List, Optional

from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger
from api.core.provider.image.schema import ImageResponse

logger = setup_logger(__name__)


# 프로바이더 설정 매핑
PROVIDER_CONFIG = {
    "flux": {
        "module": "api.core.provider.image.flux",
        "function": "flux_image_generation",
        "default_model": "flux-kontext-max",
    },
    "google": {
        "module": "api.core.provider.image.google",
        "function": "google_image_generation",
        "default_model": "gemini-3-pro-image-preview",
    },
    "openai": {
        "module": "api.core.provider.image.openai",
        "function": "openai_image_generation",
        "default_model": "gpt-image-1",
    },
}


async def image_generation(
    prompt: str,
    ref_image_url: Optional[str] = None,
    output_format: str = "png",
    aspect_ratio: str = "1:1",
    provider: str = "google",
    model: Optional[str] = None,
    s3_prefix: Optional[str] = None,
    num_samples: int = 1,
    **kwargs,
) -> List[ImageResponse]:
    """이미지 생성 프로바이더 라우터

    Args:
        prompt: 이미지 생성 프롬프트
        ref_image_url: 참조 이미지 URL
        output_format: 출력 형식
        aspect_ratio: 이미지 비율
        provider: 사용할 프로바이더
        model: 사용할 모델
        s3_prefix: S3 저장 경로
        num_samples: 생성할 이미지 개수
        **kwargs: 프로바이더별 추가 옵션

    Returns:
        List[ImageResponse]: 생성된 이미지 응답 리스트
    """
    try:
        logger.info(f"Routing image generation to provider: {provider}")

        # 프로바이더 설정 가져오기
        config = PROVIDER_CONFIG.get(provider)
        if not config:
            logger.error(f"Unsupported image provider: {provider}")
            raise ClientError(f"지원하지 않는 이미지 프로바이더입니다: {provider}")

        # 동적으로 프로바이더 모듈 import
        import importlib

        module = importlib.import_module(config["module"])
        generation_function = getattr(module, config["function"])
        default_model = config["default_model"]

        # 프로바이더별 이미지 생성 함수 호출
        result_data = await generation_function(
            prompt=prompt,
            ref_image_url=ref_image_url,
            output_format=output_format,
            aspect_ratio=aspect_ratio,
            model=model or default_model,
            s3_prefix=s3_prefix,
            num_samples=num_samples,
            **kwargs,
        )

        # 응답 구성 (프로바이더는 항상 List[dict]를 반환)
        # 각 딕셔너리는 {"url": str, "idx": int} 형태
        responses = [
            ImageResponse(
                image_url=item["url"],
                image_idx=item["idx"],
                model=model or default_model,
                metadata={"provider": provider},
            )
            for item in result_data
        ]

        logger.info(f"Image generation completed with provider: {provider}, generated {len(responses)} images")
        return responses

    except ClientError:
        # 클라이언트 오류는 그대로 재발생
        raise
    except Exception as e:
        logger.error(f"Unexpected error in image provider routing: {str(e)}", exc_info=True)
        raise ServerError("이미지 생성 라우팅 중 서버 오류가 발생했습니다")
