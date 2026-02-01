from contextvars import ContextVar, Token
from typing import Any, Optional

from pydantic import BaseModel


class RequestContext(BaseModel):
    """각 요청별로 고유하게 유지되는 메타데이터 모델

    로깅, 작업 할당, 과금 계산 등에서 현재 요청의 정보를 추적하는 데 사용
    """

    request_id: Optional[str] = None  # 요청 고유 식별자
    platform: Optional[str] = None  # 요청 출처: web, slack 등
    project: Optional[str] = None  # 고객사: 삼성생명, 삼성화재 등
    channel: Optional[str] = None  # 플랫폼 내 세부 채널
    user_id: Optional[str] = None  # 플랫폼별 사용자 ID
    core: Optional[str] = None  # 처리 중인 핵심 모듈 경로


# 비동기 태스크별로 격리되는 요청 컨텍스트 저장소
request_context: ContextVar[RequestContext] = ContextVar("request_context", default=RequestContext())


def get_context(key: str, default: Any = None) -> Any:
    """현재 요청 컨텍스트에서 특정 필드 값 조회

    Example: get_context("user_id") -> "user123"
    """
    return getattr(request_context.get(), key, default)


def set_context(context: RequestContext) -> Token:
    """새로운 요청 컨텍스트 설정

    Returns:
        Token: 이전 상태로 되돌리기 위한 복원 토큰
    """
    return request_context.set(context)


def reset_context(context_token: Token) -> None:
    """컨텍스트를 set_context() 호출 이전 상태로 복원

    중첩된 컨텍스트 처리 시 이전 상태로 안전하게 되돌리기 위해 사용
    """
    request_context.reset(context_token)


def get_request_context() -> RequestContext:
    """현재 요청의 전체 컨텍스트 객체 반환"""
    return request_context.get()


def set_core(core_name: str) -> None:
    """현재 처리 중인 핵심 모듈 정보 업데이트

    Args:
        core_name: 모듈명 (예: "adcopy_generation", "adcopy_review", "report_comment")
    """
    context = request_context.get()
    if context is not None:
        context.core = core_name
        request_context.set(context)
