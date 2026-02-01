import json
import sys
import traceback
from typing import Any, Callable, Dict

from fastapi import Request, Response
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from api.common.context.request_context import get_context
from api.common.error.exception import GenAIError
from api.common.util.logger import setup_logger
from api.database.client import add_error_log

logger = setup_logger(__name__)


async def get_response_info(request: Request, error: Exception = None) -> Dict[str, Any]:
    """
    요청과 응답 정보를 수집하는 함수
    """
    # 요청 정보 수집
    req_body = None

    try:
        # 요청 본문이 있고 multipart/form-data가 아닌 경우에만 처리
        if (
            hasattr(request.state, "req_body")
            and request.headers.get("content-type")
            and not request.headers.get("content-type").startswith("multipart/form-data")
        ):
            req_body = json.loads(request.state.req_body.decode("utf-8"))
    except Exception as e:
        logger.exception(e)

    error_type = error.__class__.__name__
    message = str(error.detail) if isinstance(error, HTTPException) else str(error)
    stack_trace = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    status_code = error.status_code if isinstance(error, HTTPException) else 500

    try:
        module_file = sys.modules[error.__class__.__module__].__file__
    except (KeyError, AttributeError):
        module_file = "built-in exception"

    return {
        "message": message,
        "error_type": error_type,
        "status_code": status_code,
        "stack_trace": stack_trace,
        "module": module_file,
        "function": error.__class__.__name__,
        "request_body": req_body,
    }


class ErrorLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        error = None
        response = None

        try:
            # 요청 처리
            response = await call_next(request)
        except GenAIError as e:
            error = e
            logger.exception(e)
        except Exception as e:
            error = e
            logger.exception(e)
        finally:
            # GenAIError는 제외
            if error and not isinstance(error, GenAIError):
                # 응답 정보 수집
                log_info = await get_response_info(request, error)

                add_error_log(
                    message=log_info["message"],
                    error_type=log_info["error_type"],
                    status_code=log_info["status_code"],
                    stack_trace=log_info["stack_trace"],
                    module=log_info["module"],
                    function=log_info["function"],
                    request_id=get_context("request_id"),
                )

            return response
