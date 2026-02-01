import json
import re
import time
import urllib.parse
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.middleware.base import BaseHTTPMiddleware, _StreamingResponse

from api.common.config.setting import get_config
from api.common.context.request_context import get_context
from api.database.client import add_api_log

# 로깅하지 않을 URL 패턴들
SKIP_LOGGING_PATTERNS = [
    ".json",
    "/docs",
    "/redoc",
    "/openapi",
    "/favicon",
    ".js",
    ".css",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".aspx",
    ".php",
    "/static/",
    "/assets/",
]
# 정규식 패턴 컴파일
SKIP_LOGGING_REGEX = re.compile("|".join(f"({pattern})" for pattern in SKIP_LOGGING_PATTERNS))


class APILoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # ELB 헬스 체크 요청인 경우 로깅하지 않고 바로 처리
        user_agent = request.headers.get("user-agent", "")
        if "ELB-HealthChecker" in user_agent:
            return await call_next(request)

        # 요청 시작 시간 기록
        start_time = time.time()

        # 요청 정보 수집
        method = request.method
        url = str(request.url)

        # 등록된 도메인이 아닌 요청은 패스
        if get_config().DOMAIN not in url:
            return await call_next(request)

        # 잘못된 url 패턴 체크 (정규식 사용)
        if SKIP_LOGGING_REGEX.search(url):
            return await call_next(request)

        # 요청 파라미터 수집
        query_params = dict(request.query_params)
        try:
            body = await request.body()
            body_str = body.decode() if body else None
            # payload=로 시작하면 URL 디코딩 적용
            if body_str and body_str.startswith("payload="):
                body_str = urllib.parse.unquote_plus(body_str)
                body_str = body_str.replace("payload=", "")
        except:
            body_str = None

        response = None
        try:
            response = await call_next(request)
        except Exception as e:
            # 실행 시간 계산
            run_time = time.time() - start_time

            # API 로그 저장
            add_api_log(
                domain=request.url.hostname,
                run_time=run_time,
                status_code=500,
                user_agent=user_agent,
                method=method,
                req_url=url,
                req_param=json.dumps(query_params) if query_params else None,
                req_body=body_str,
                res_body=str(e),
                request_id=get_context("request_id"),
            )
            raise e

        # 실행 시간 계산
        run_time = time.time() - start_time

        # 응답 본문 수집
        response_body = None
        if isinstance(response, JSONResponse):
            response_body = response.body.decode()
        elif isinstance(response, (StreamingResponse, _StreamingResponse)):
            try:
                body = b""
                async for chunk in response.body_iterator:
                    body += chunk

                # 비동기 이터레이터 생성
                async def async_iterator():
                    yield body

                response.body_iterator = async_iterator()
                response_body = body.decode()
            except Exception as e:
                response_body = f"Streaming Response Error: {str(e)}"
        elif hasattr(response, "body"):
            try:
                response_body = response.body.decode()
            except:
                pass

        # API 로그 저장
        add_api_log(
            domain=request.url.hostname,
            run_time=run_time,
            status_code=response.status_code,
            user_agent=user_agent,
            method=method,
            req_url=url,
            req_param=json.dumps(query_params) if query_params else None,
            req_body=body_str,
            res_body=response_body,
            request_id=get_context("request_id"),
        )

        return response
