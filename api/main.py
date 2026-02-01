from contextlib import asynccontextmanager

import uvicorn
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.common.config.setting import get_config, setup_env
from api.common.job.db_checker.checker import (
    delete_old_event_log,
    drop_old_tables_samsungfire,
    drop_old_tables_samsunglife,
)
from api.common.job.webpage_checker.checker import check_website_status
from api.common.util.logger import setup_logger
from api.core.jira_automation.config import JiraAutomationConfig
from api.middleware.api_logging import APILoggingMiddleware
from api.middleware.error_logging import ErrorLoggingMiddleware
from api.middleware.system_logging import LoggingMiddleware
from api.router import index, monitor
from api.router.slack.madbot import madbot
from api.router.web import adcopy_generation, adcopy_review, get_project_name, image_editor, odbc, scraper

setup_env()  # 환경 변수 생성
logger = setup_logger(__name__)
scheduler = BackgroundScheduler()
# 30분 마다 서비스 상태 체크
scheduler.add_job(check_website_status, "cron", minute="*/30", id="check_website_status")
# 3일에 한 번 오전 3시에 생성이 3일 이상 지난 테이블 삭제 실행(삼성화재 AI 리포트코멘트 파트)
scheduler.add_job(drop_old_tables_samsungfire, "cron", day="*/3", hour=3, minute=0, id="drop_old_tables_samsungfire")
# 3일에 한 번 오전 3시에 생성이 3일 이상 지난 테이블 삭제 실행(삼성생명 AI 리포트코멘트 파트)
scheduler.add_job(drop_old_tables_samsunglife, "cron", day="*/3", hour=3, minute=0, id="drop_old_tables_samsunglife")
# 3일에 한 번 오전 3시에 생성 후 7일이 지난 이벤트 로그 데이터 삭제 실행
scheduler.add_job(delete_old_event_log, "cron", day="*/3", hour=3, minute=0, id="delete_old_event_log")
# 25분마다 Jira Automation 설정 캐시 새로고침 (30분 TTL 대비)
scheduler.add_job(JiraAutomationConfig.refresh_cache, "cron", minute="*/25", id="refresh_jira_automation_config")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ==================== 메모리 프로파일링 ====================
    # tracemalloc은 5-10% 메모리 오버헤드 발생
    # 워커 수가 4개일 때는 메모리 부담으로 비활성화
    # 워커 수를 더 줄일 때 다시 활성화 예정 (DCTC-431)
    # ===========================================================
    # tracemalloc.start()
    # logger.info("tracemalloc started for memory monitoring")

    scheduler.start()

    # Jira Automation 설정 캐시 워밍업 (서버 시작 시)
    try:
        JiraAutomationConfig.get_story_types(force_refresh=True)
        logger.info("Jira Automation config cache warmed up successfully")
    except Exception as e:
        logger.error(f"Failed to warm up Jira Automation config cache: {e}", exc_info=True)

    yield
    scheduler.shutdown(wait=False)


def create_app():
    app = FastAPI(
        docs_url=get_config().DOCS_URL, redoc_url=get_config().REDOC_URL, lifespan=lifespan, max_upload_size=200_000_000
    )
    # 로깅 미들웨어 추가
    app.add_middleware(LoggingMiddleware)
    # 에러 로깅 미들웨어 추가
    app.add_middleware(ErrorLoggingMiddleware)
    # API 로깅 미들웨어 추가
    app.add_middleware(APILoggingMiddleware)
    # CORS 설정
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
        max_age=3600,
    )
    # Index
    app.include_router(index.router)
    # Slack Bots
    app.include_router(madbot.router, prefix="/slack/madbot", tags=["Madobi"])
    # Web API
    app.include_router(odbc.router, prefix="/web/athena", tags=["Web Athena"])
    app.include_router(adcopy_generation.router, prefix="/web/adcopy", tags=["Web Adcopy Generation"])
    app.include_router(adcopy_review.router, prefix="/web/media-review", tags=["Web Adcopy Validation"])
    app.include_router(scraper.router, prefix="/web/crawler", tags=["Web Crawler"])
    app.include_router(image_editor.router, prefix="/web/image-to-creative", tags=["Web Image Editor"])
    app.include_router(get_project_name.router, prefix="/web/project", tags=["Get Project List"])

    # Monitor API
    app.include_router(monitor.router, prefix="/monitor", tags=["Monitor"])

    return app


if __name__ == "__main__":
    uvicorn.run("api.main:create_app", host="0.0.0.0", port=80, access_log=False, reload=True, timeout_keep_alive=65)
