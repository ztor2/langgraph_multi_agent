import datetime
import os

from fastapi import APIRouter
from slack_sdk import WebClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.database.client import engine
from api.database.model import EventLog
from api.handler.slack.madbot.util import get_user_files
from api.handler.slack.madbot.workflow import MadbotWorkflow

logger = setup_logger(__name__)

router = APIRouter()


async def call_madbot(slack_message: dict, use_db_check: bool = True):
    """매도비 호출 시 워크플로우 실행"""
    event = slack_message.get("event")
    if not event:
        logger.warning(f"이벤트가 없습니다. Slack 메시지: {slack_message}")
        raise ServerError(f"이벤트가 없습니다. Slack 메시지: {slack_message}")

    channel = event.get("channel")
    thread_ts = event.get("thread_ts") or event.get("ts")
    execution_key = event.get("client_msg_id") or event.get("ts")
    if not execution_key:
        logger.error(f"실행 키를 결정할 수 없습니다. 이벤트: {event}")
        return

    if use_db_check:
        with Session(engine) as session:
            try:
                new_event_log = EventLog(event_key=execution_key)
                session.add(new_event_log)
                session.commit()
            except IntegrityError:
                session.rollback()
                logger.warning(f"중복 실행 감지 - 키: {execution_key}")
                return
            except Exception as e:
                session.rollback()
                logger.error(f"데이터베이스 오류 - 키: {execution_key}: {e}")
                return

    channel = event.get("channel")
    thread_ts = event.get("thread_ts") or event.get("ts")
    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    start_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    logger.info(f"SLACKBOT INVOKED - CHANNEL: {channel} | BOT_ID: {get_config().SLACK_BOT_ID}")

    log_channel = get_config().LOG_SLACK_CHANNEL
    thread_id = f"{channel.lower()}-{thread_ts.replace('.', '-')}"

    log_thread_ts = None
    if log_channel != channel:
        log_response = client.chat_postMessage(channel=log_channel, text="매도비 호출")
        log_thread_ts = log_response.data.get("ts")

    user_message = event.get("text", None)  # 워크플로우에서 검증 처리

    #### 재시도 여부 확인
    is_retry = event.get("is_retry", False)

    #### 사용자 업로드 파일 가져오기
    user_files = []
    if event.get("files"):
        s3_prefix = os.path.join("generative", "madbot", thread_id, "images")
        user_files = get_user_files(
            client=client, channel=channel, thread_ts=thread_ts, event_ts=event.get("ts"), s3_prefix=s3_prefix
        )
    else:
        user_files = None

    #### 워크플로우 실행
    try:
        logger.info("워크플로우 진입")
        workflow = MadbotWorkflow(client)
        result = await workflow.run(
            channel=channel,
            thread_ts=thread_ts,
            ts=event.get("ts"),
            client_msg_id=event.get("client_msg_id"),
            thread_id=thread_id,
            log_channel=log_channel,
            log_thread_ts=log_thread_ts,
            user_message=user_message,
            user_files=user_files,
            is_retry=is_retry,
        )

        #### 워크플로우 실행 결과 확인
        # 워크플로우에서 모든 결과 전송을 처리하므로 성공/실패만 확인
        if result:
            logger.info("워크플로우 실행 완료")

        # 소요 시간 계산
        end_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        duration = (
            datetime.datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
            - datetime.datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
        ).total_seconds()
        min, sec = divmod(duration, 60)
        duration = f"{int(min)}m {int(sec)}s" if min > 0 else f"{int(sec)}s"

        # 작업 로깅
        task_type_raw = result.get("task_type")
        if task_type_raw:
            task_type = str(task_type_raw).split(".")[-1]
            if result.get("image_request_type"):
                image_request_type = str(result.get("image_request_type")).split(".")[-1]
                if image_request_type == "IMAGE_RESIZE":
                    task_type += f" - {image_request_type}"
                elif not result.get("width") and not result.get("height"):
                    task_type += f" - {image_request_type}"
                elif result.get("width") and result.get("height"):
                    task_type += f" - {image_request_type} + RESIZE"
        else:
            # task_type이 None인 경우
            task_type = "UNKNOWN"
            error_message = result.get("error_message", "No error message")
            logger.warning(f"Workflow completed with task_type=None | Error: {error_message}")

        logger.info(f"Workflow completed | Task type: {task_type} | Duration: {duration}")
        if log_channel != channel and log_thread_ts:
            client.chat_postMessage(
                channel=log_channel,
                thread_ts=log_thread_ts,
                text=f"워크플로우 완료 - 작업 유형: {task_type} | 소요 시간: {duration}",
            )

    except Exception as e:
        logger.exception(f"워크플로우 오류 발생: {str(e)}")
        error_msg = f"워크플로우 실행 중 오류가 발생했습니다: {str(e)}"
        client.chat_postMessage(channel=channel, text=error_msg, thread_ts=thread_ts)
        raise ServerError(f"워크플로우 오류 발생: {str(e)}")
