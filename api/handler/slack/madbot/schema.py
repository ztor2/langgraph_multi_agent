from enum import Enum
from typing import List, Optional, TypedDict

from pydantic import BaseModel, Field


class TaskType(str, Enum):
    """작업 타입 분류"""

    GENERAL_CHAT = "general_chat"
    GENERAL_SEARCH_CHAT = "general_search_chat"
    IMAGE_TASK = "image_task"
    PDF_CONVERSION = "pdf_conversion"
    SAMSUNGFIRE_REVIEWER = "samsungfire_reviewer"
    UNKNOWN = "unknown"


class ImageTaskType(str, Enum):
    """이미지 작업 타입 분류"""

    TEXT_TO_IMAGE = "text_to_image"
    IMAGE_TO_IMAGE = "image_to_image"
    MULTI_IMAGE_TO_IMAGE = "multi_image_to_image"
    IMAGE_REMOVE_BACKGROUND = "image_remove_background"
    IMAGE_RESIZE = "image_resize"
    IMAGE_UPSCALE = "image_upscale"


class TaskClassifierResponse(BaseModel):
    """작업 분류 응답 모델"""

    type: TaskType = Field(description="사용자 요청의 작업 타입")


class ImageTaskClassifierResponse(BaseModel):
    """이미지 요청 분류 응답 모델"""

    image_task_type: ImageTaskType = Field(description="이미지 작업 타입")
    target_image_tags: Optional[List[str]] = Field(
        default=None, description="대화 기록 중 사용자 요청에 해당되는 이미지 태그 리스트"
    )
    width: Optional[int] = Field(default=None, description="이미지 너비")
    height: Optional[int] = Field(default=None, description="이미지 높이")
    num_samples: Optional[int] = Field(default=None, description="생성할 이미지 수")
    provider: str = Field(default="flux", description="사용할 이미지 생성 프로바이더 (flux, google, openai)")
    upscale_option: Optional[int] = Field(default=None, description="업스케일 배율 (2 또는 4)")


class MadbotState(TypedDict):
    """MadBot 워크플로우 전체 상태"""

    # Slack 관련 메타 정보
    channel: str
    thread_ts: str
    ts: str
    client_msg_id: str
    log_channel: str
    log_thread_ts: str
    thread_id: str

    # 대화 정보
    user_message: str
    user_files: List[dict]  # 리듀서로 관리: 빈 리스트로 초기화하고 파일 업로드시 추가
    chat_history: List[dict]
    image_history: List[dict]  # 이미지 메타데이터 저장
    chat_history_summary: Optional[str]  # 대화 기록 요약

    # 이미지 작업 정보
    target_image_tags: Optional[List[str]]  # 작업 대상 이미지 태그 리스트
    target_image_urls: Optional[List[str]]  # 작업 대상 이미지 URL 리스트
    width: Optional[int]
    height: Optional[int]
    num_samples: Optional[int]
    provider: Optional[str]  # 이미지 생성 프로바이더 (flux, google, openai)
    upscale_option: Optional[int]  # 업스케일 배율 (2 또는 4, 기본값 2)

    # 워크플로우 결과 정보
    result_images: Optional[List[dict]]  # 사용자에게 전달되는 결과 이미지 (ImageResponse)
    result_message: Optional[str]  # 사용자에게 전달되는 텍스트 메시지
    blocks: Optional[List[dict]]  # 사용자에게 전달되는 블록 데이터
    error: Optional[str]  # 에러 종류
    error_message: Optional[str]  # 사용자에게 전달되는 에러 메시지
    is_retry: Optional[bool]  # 재시도 여부

    # 작업 분류 결과
    task_type: Optional[TaskType]
    image_task_type: Optional[ImageTaskType]
