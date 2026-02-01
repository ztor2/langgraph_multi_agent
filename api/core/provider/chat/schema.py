"""채팅 프로바이더 스키마 정의"""

from typing import Optional

from pydantic import BaseModel, Field


class ChatResponse(BaseModel):
    """chat_completion 결과 반환 스키마"""

    content: str = Field(..., description="응답 내용")
    model: Optional[str] = Field(None, description="사용된 모델명")
