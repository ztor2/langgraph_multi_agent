import uuid
from datetime import UTC, datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class ApiLog(SQLModel, table=True):
    """
    API 요청/응답 로그 테이블
    - API 호출에 대한 상세 정보와 성능 측정을 위한 로그
    """

    __tablename__ = "api_log"

    idx: Optional[int] = Field(default=None, primary_key=True)
    request_id: Optional[str] = Field(default_factory=lambda: str(uuid.uuid4()), max_length=36)  # 요청 트래킹 ID
    domain: str = Field(max_length=1024)  # API 도메인
    user_agent: Optional[str] = Field(default=None, max_length=256)  # User Agent 정보
    method: Optional[str] = Field(default=None, max_length=24)  # HTTP 메서드 (GET, POST, PUT, DELETE)
    req_url: Optional[str] = Field(default=None, max_length=256)  # 요청 URL
    req_param: Optional[str] = Field(default=None, max_length=256)  # 요청 파라미터
    req_body: Optional[str] = Field(default=None, max_length=4096)  # 요청 본문
    res_body: Optional[str] = Field(default=None, max_length=4096)  # 응답 본문
    run_time: float = Field()  # API 실행 시간 (초)
    status_code: int = Field()  # HTTP 상태 코드
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))  # 로그 생성 시간


class ErrorLog(SQLModel, table=True):
    """
    에러/예외 로그 테이블
    - 시스템에서 발생하는 모든 에러와 예외를 기록
    """

    __tablename__ = "error_log"

    idx: Optional[int] = Field(default=None, primary_key=True)
    request_id: Optional[str] = Field(default_factory=lambda: str(uuid.uuid4()), max_length=36)  # 요청 트래킹 ID
    status_code: int = Field(default=None)
    error_type: str = Field(default=None, max_length=100)  # 에러 타입 (예: ValueError, KeyError)
    message: str  # 에러 메시지
    stack_trace: Optional[str] = Field(default=None)  # 스택 트레이스
    module: Optional[str] = Field(default=None, max_length=256)  # 에러 발생 모듈/파일
    function: Optional[str] = Field(default=None, max_length=100)  # 에러 발생 함수
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))  # 에러 발생 시간


class SystemLog(SQLModel, table=True):
    """
    시스템 로그 테이블
    - 시스템에서 발생하는 모든 로그 데이터를 기록
    """

    __tablename__ = "system_log"

    idx: Optional[int] = Field(default=None, primary_key=True)
    request_id: Optional[str] = Field(default_factory=lambda: str(uuid.uuid4()), max_length=36)  # 요청 트래킹 ID
    platform: Optional[str] = Field(default=None, max_length=50)  # 플랫폼명
    project: Optional[str] = Field(default=None, max_length=50)  # 고객사명
    channel: Optional[str] = Field(default=None, max_length=100)  # 채널명
    user_id: Optional[str] = Field(default=None, max_length=100)  # 사용자 ID
    core: Optional[str] = Field(default=None, max_length=100)  # 코어명
    level: str = Field(max_length=20)  # 로그 레벨 (INFO, WARNING, ERROR, DEBUG, CRITICAL)
    message: str  # 로그 메시지
    module: Optional[str] = Field(default=None, max_length=256)  # 로그 발생 모듈/파일
    function: Optional[str] = Field(default=None, max_length=100)  # 로그 발생 함수
    line_number: Optional[int] = Field(default=None)  # 로그 발생 라인 번호
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))  # 로그 생성 시간


class EventLog(SQLModel, table=True):
    __tablename__ = "event_log"

    event_key: str = Field(primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
