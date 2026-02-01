from typing import List, Optional

from pydantic import BaseModel, Field

from api.common.config.constant import PROJECT_NAME_MAP


class AdcopyLikeModel(BaseModel):
    """Model for saving like adcopy feedback."""

    project: str = Field(...)
    adcopy: str = Field(...)
    reason: Optional[str] = Field(default=None, description="Like 사유 (선택)")
    provider: Optional[str] = Field(default=None, description="AI 모델 프로바이더")
    prompt: Optional[str] = Field(default=None, description="카피 생성 시 사용한 프롬프트")


class AdcopyDislikeModel(BaseModel):
    """Model for saving dislike adcopy feedback."""

    project: str = Field(...)
    adcopy: str = Field(...)
    reason: Optional[str] = Field(default=None, description="Dislike 사유 (선택)")
    provider: Optional[str] = Field(default=None, description="AI 모델 프로바이더")
    prompt: Optional[str] = Field(default=None, description="카피 생성 시 사용한 프롬프트")


class AdcopyRequest(BaseModel):
    """Request model for adcopy generation."""

    text_input: str = Field(description="광고 문구 생성을 위한 기본 텍스트 입력값, 요청사항을 그대로 입력")
    url_input: Optional[str] = Field(default=None, description="참고할 웹페이지 URL")
    project_name: str = Field(
        default="ssg",
        description="프로젝트 키",
    )
    num_copies: int = Field(
        default=5,
        ge=1,
        le=15,
        description="생성할 광고 카피 개수 (1-15개, 기본값: 5)",
    )
    provider: str = Field(
        default="openai",
        description="사용할 AI 모델 프로바이더 (openai, anthropic, google 중 선택)",
    )
    length_limit: Optional[int] = Field(
        default=None,
        ge=10,
        le=200,
        description="광고 카피 길이 제한 (10-200, 선택사항). 지정 시 해당 길이 이내로 생성",
    )
    length_limit_type: str = Field(
        default="len",
        description="길이 제한 타입 (len: 문자 수, lenb: 바이트 수)",
    )
    preset_id: Optional[int] = Field(
        default=None,
        description="사용할 프리셋 ID (선택사항). 지정 시 해당 프리셋을 프롬프트에 추가",
    )
    use_feedback: bool = Field(
        default=False,
        description="피드백 데이터 반영 여부. True일 경우 저장된 좋아요/싫어요 피드백을 분석하여 카피 생성에 반영",
    )


class CrawlerRequest(BaseModel):
    """Request model for crawler data."""

    campaign: Optional[str] = None


class GuideRequest(BaseModel):
    """Request model for guide checking."""

    textInput: str


class AdcopyDeleteModel(BaseModel):
    """Delete model for adcopy data."""

    project: str
    adcopy: str


class DeleteAllFeedbackModel(BaseModel):
    """Delete all feedback for a project."""

    project: str


class AdcopyItem(BaseModel):
    """Individual adcopy item with strategy."""

    adcopy: str = Field(..., description="생성된 광고 카피")
    strategy: str = Field(..., description="카피 생성 전략 및 의도")


class AdcopyGenerationResponse(BaseModel):
    """Response model for adcopy generation (LLM output schema + API response)."""

    adcopies: List[AdcopyItem] = Field(..., min_length=1, max_length=15, description="생성된 광고 카피 목록 (1-15개)")
    status: Optional[str] = Field(
        default=None,
        description="생성 상태 (generating, validating, retrying, completed, partial_success)",
    )
    warnings: Optional[List[str]] = Field(default=None, description="경고 메시지 목록 (길이 제한 미준수 카피 제외 등)")


class CrawlerResponse(BaseModel):
    """Response model for crawler data."""

    crawler_datas: List[str]


class AdcopyData(BaseModel):
    """Model for copy data storage."""

    text: str
    reason: Optional[str] = None


class AdcopyDataResponse(BaseModel):
    """Response model for adcopy data retrieval."""

    like_copies: List[AdcopyData]
    dislike_copies: List[AdcopyData]


class PresetModel(BaseModel):
    """Model for adcopy preset."""

    id: Optional[int] = Field(default=None, description="프리셋 ID (DB 자동 생성)")
    project: str = Field(..., description="프로젝트 키")
    name: str = Field(..., max_length=100, description="프리셋 이름 (최대 100자)")
    content: str = Field(..., description="프리셋 내용 (카피 생성 가이드 텍스트)")
    created_at: Optional[str] = Field(default=None, description="생성 시각")
    updated_at: Optional[str] = Field(default=None, description="수정 시각")


class CreatePresetRequest(BaseModel):
    """Request model for creating a preset."""

    project: str = Field(..., description="프로젝트 키")
    name: str = Field(..., max_length=100, description="프리셋 이름 (최대 100자)")
    content: str = Field(..., description="프리셋 내용 (카피 생성 가이드 텍스트)")


class UpdatePresetRequest(BaseModel):
    """Request model for updating a preset."""

    id: int = Field(..., description="프리셋 ID")
    name: str = Field(..., max_length=100, description="프리셋 이름 (최대 100자)")
    content: str = Field(..., description="프리셋 내용 (카피 생성 가이드 텍스트)")


class DeletePresetRequest(BaseModel):
    """Request model for deleting a preset."""

    id: int = Field(..., description="프리셋 ID")


class PresetListResponse(BaseModel):
    """Response model for preset list."""

    presets: List[PresetModel] = Field(..., description="프리셋 목록")
