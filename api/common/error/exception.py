import inspect
import sys
import traceback
from typing import Any

from starlette import status
from starlette.exceptions import HTTPException

from api.common.context.request_context import get_context
from api.database.client import add_error_log


class GenAIError(HTTPException):
    """GenAI Exception"""

    def __init__(self, status_code: int, detail: Any = None) -> None:
        super().__init__(status_code=status_code, detail=str(detail))

        frames = inspect.stack()
        frame = frames[2] if len(frames) > 2 else frames[1]

        self.file_name = frame.filename
        self.lineno = frame.lineno
        self.func_name = frame.function

        # 현재 예외 정보 가져오기
        exc_type, exc_value, exc_traceback = sys.exc_info()
        if exc_traceback:
            self.stack_trace = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        else:
            self.stack_trace = None

        # 에러 로그 저장
        add_error_log(
            message=str(detail),
            error_type=self.__class__.__name__,
            status_code=self.status_code,
            stack_trace=self.stack_trace,
            module=self.file_name,
            function=self.func_name,
            request_id=get_context("request_id"),
        )

    def __repr__(self) -> str:
        class_name = self.__class__.__name__
        return (
            f"{class_name}("
            f"status_code={self.status_code!r}, "
            f"detail={self.detail!r}, "
            f"file_name={self.file_name!r}({self.detail!r}), "
            f"func_name={self.func_name!r})"
        )


class ServerError(GenAIError):
    """예상치 못한 서버 내부 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail)


class InvalidTokenError(GenAIError):
    """잘못된 토큰 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


class ExpiredTokenError(GenAIError):
    """만료된 토큰 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


class TooManyRequestsError(GenAIError):
    """너무 많은 요청으로 인한 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)


class NotFoundError(GenAIError):
    """존재하지 않는 정보 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class AlreadyExistError(GenAIError):
    """이미 존재하는 정보 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class AlreadyChangedError(GenAIError):
    """이미 변경된 정보 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class WrongInputError(GenAIError):
    """잘못된 입력 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class NotAllowedOperationError(GenAIError):
    """허용되지 않는 동작 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class ForbiddenRequestError(GenAIError):
    """허용하지 않는 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class BadRequestError(GenAIError):
    """잘못된 요청"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class ConflictError(GenAIError):
    """중복된 요청"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class BadGatewayError(GenAIError):
    """Gateway 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)


class RequestTimeoutError(GenAIError):
    """요청 시간 초과"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_408_REQUEST_TIMEOUT, detail=detail)


class HttpConnectionError(GenAIError):
    """HTTP 연결 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail)


class GatewayTimeoutError(GenAIError):
    """Gateway 시간 초과 오류"""

    def __init__(self, detail: Any = None) -> None:
        super().__init__(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=detail)


class AuthenticationError(GenAIError):
    """API 인증 오류"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


class QuotaError(GenAIError):
    """사용 한도 및 요금제 관련 오류"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)


class APIServerError(GenAIError):
    """서버 오류"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail)


class ReplicateAPIError(GenAIError):
    """Replicate API 클라이언트 오류"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class ServerError(GenAIError):
    """서버 오류 (5xx)"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail)


class ClientError(GenAIError):
    """클라이언트 오류 (4xx)"""

    def __init__(self, detail: Any = None):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
