import json
import logging
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from api.common.context.request_context import RequestContext, get_context, reset_context, set_context
from api.database.client import add_system_log


class LoggingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        # 기존 로깅 핸들러 제거
        root_logger = logging.getLogger()
        root_logger.handlers = []

        # 로깅 레벨 설정
        root_logger.setLevel(logging.INFO)

        # 커스텀 핸들러 추가
        handler = LoggingHandler()
        root_logger.addHandler(handler)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # 요청 ID를 로깅 컨텍스트에 추가
        request_id = str(uuid.uuid4())

        # 플랫폼 정보 설정
        platform = self._get_platform_from_url(str(request.url))

        # 기본 컨텍스트 정보 설정
        context = RequestContext(
            request_id=request_id, platform=platform, project=None, channel=None, user_id=None, core=None
        )

        # 플랫폼 구분
        try:
            if platform == "slack":
                body = await request.body()
                body_str = body.decode() if body else None

                if body_str:
                    try:
                        body_data = json.loads(body_str)
                        if "payload" in body_data:
                            # _post_actions 케이스
                            payload = body_data["payload"]
                            context.channel = payload.get("channel")
                            context.user_id = payload.get("user")
                        elif "event" in body_data:
                            # _post_slack_agent 케이스
                            event = body_data["event"]
                            context.channel = event.get("channel")
                            context.user_id = event.get("user")
                    except json.JSONDecodeError as e:
                        logging.error(f"JSON parsing error: {str(e)}")
            elif platform == "web":
                # 쿼리 파라미터에서 campaign 정보 확인
                campaign = request.query_params.get("campaign")
                if campaign:
                    context.project = campaign
                else:
                    # request body에서 campaign 정보 확인
                    body = await request.body()
                    if body:
                        try:
                            body_data = json.loads(body.decode())
                            context.project = body_data.get("campaign")
                        except json.JSONDecodeError as e:
                            logging.error(f"JSON parsing error: {str(e)}")
        except Exception as e:
            logging.exception(f"Error in LoggingMiddleware dispatch: {str(e)}")

        # 컨텍스트 설정
        context_token = set_context(context)

        try:
            response = await call_next(request)
            return response
        except Exception as e:
            # 에러 발생 시 로깅
            logging.exception(f"Request failed: {str(e)}")
            raise
        finally:
            reset_context(context_token)

    def _get_platform_from_url(self, url: str) -> str:
        """URL에서 플랫폼 정보를 추출"""
        if "matomation" in url:
            return "web"
        elif "slack" in url:
            return "slack"
        return "unknown"


class LoggingHandler(logging.Handler):
    def emit(self, record):
        try:
            # 로그 레벨
            level = record.levelname

            # 로그 메시지
            message = record.getMessage()

            # 로그 레코드에서 모듈 정보 가져오기
            module_path = record.name

            # api 디렉토리에서 발생한 로그인지 확인
            if not module_path.startswith("api."):
                return

            # 함수명과 라인 번호 (extra에서 가져오거나 기본값 사용)
            function = getattr(record, "function", record.funcName)
            line_number = getattr(record, "line_number", record.lineno)

            # DB에 로그 저장
            add_system_log(
                level=level,
                message=message,
                module=module_path,
                function=function,
                line_number=line_number,
                request_id=get_context("request_id"),
                platform=get_context("platform"),
                project=get_context("project"),
                channel=get_context("channel"),
                user_id=get_context("user_id"),
                core=get_context("core"),
            )
        except Exception as e:
            logging.exception(f"LoggingHandler failed: {str(e)}")
