from fastapi import APIRouter
from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.report_comment.samsunglife import agent, prep

logger = setup_logger(__name__)
router = APIRouter()


def get_slack_client():
    return WebClient(token=get_slack_key()["SLACK_TOKEN"])


def generate_report_comment(report_option: dict):
    report_date = report_option["report_date"]

    client = get_slack_client()
    response = client.chat_postMessage(
        channel=get_config().LOG_SLACK_CHANNEL, text=f"삼성생명 AI 리포트 코멘트 생성 호출"
    )
    log_thread_ts = response.get("ts")

    try:
        prep.data_prep(report_date=report_date)
        report_comment = agent.report_agent(report_option=report_option)

        client.chat_postMessage(
            channel=report_option["channel_id"],
            thread_ts=report_option["thread_ts"],
            text=f"리포트가 생성되었습니다. \n\n{report_comment}",
        )

        client.chat_postMessage(
            channel=get_config().LOG_SLACK_CHANNEL,
            thread_ts=log_thread_ts,
            text=f"리포트가 생성되었습니다. \n\n{report_comment}",
        )
        return report_comment

    except Exception as e:
        client.chat_postMessage(
            channel=report_option["channel_id"],
            thread_ts=report_option["thread_ts"],
            text=f"리포트 생성 중 오류가 발생했습니다: \n\n{str(e)}",
        )
        raise ServerError(e)
