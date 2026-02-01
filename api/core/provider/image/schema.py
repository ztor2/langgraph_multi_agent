"""이미지 생성 스키마 정의"""

from typing import Optional

from pydantic import BaseModel, Field


class ImageGenerationRequest(BaseModel):
    """이미지 생성 요청 스키마"""

    prompt: str = Field(..., description="이미지 생성 프롬프트")
    ref_image_url: Optional[str] = Field(None, description="참조 이미지 URL")
    output_format: str = Field("png", description="출력 형식")
    aspect_ratio: str = Field("1:1", description="이미지 비율")
    provider: str = Field("flux", description="이미지 생성 프로바이더")
    model: Optional[str] = Field(None, description="사용할 모델명")
    s3_prefix: Optional[str] = Field(None, description="S3 저장 경로 prefix")
    num_samples: int = Field(1, description="생성할 이미지 개수")


class ImageResponse(BaseModel):
    """이미지 생성 결과 스키마"""

    image_url: str = Field(..., description="이미지 생성 결과 URL")
    image_idx: int = Field(..., description="이미지 인덱스 번호")
    model: str = Field(..., description="사용된 모델명")
    prompt: Optional[str] = Field(None, description="이미지 생성에 사용된 프롬프트")
    metadata: Optional[dict] = Field(None, description="추가 메타데이터")
