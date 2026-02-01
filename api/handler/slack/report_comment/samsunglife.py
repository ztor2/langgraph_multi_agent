import json
from datetime import datetime

from slack_sdk import WebClient
from starlette.background import BackgroundTasks
from starlette.responses import Response

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import log_core, setup_logger
from api.core.report_comment.samsunglife import config as C
from api.core.report_comment.samsunglife.generator import generate_report_comment

logger = setup_logger(__name__)


def get_slack_client():
    return WebClient(token=get_slack_key()["SLACK_TOKEN"])


def call_report_comment_samsunglife(form, trigger_id, channel_id):
    client = get_slack_client()
    client.chat_postMessage(channel=get_config().PAYLOAD_LOG_CHANNEL, text=str(form))

    response = client.chat_postMessage(
        channel=channel_id,
        text="리포트 생성 기능을 실행합니다.",
    )
    thread_ts = response.get("ts")
    channel_metadata = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts})

    today = datetime.now().strftime("%Y-%m-%d")
    cur_start, cur_end, pre_start, pre_end = C.Util.get_default_dates(today)
    cur_start, cur_end, pre_start, pre_end = (
        cur_start.strftime("%Y-%m-%d"),
        cur_end.strftime("%Y-%m-%d"),
        pre_start.strftime("%Y-%m-%d"),
        pre_end.strftime("%Y-%m-%d"),
    )

    modal_view = {
        "type": "modal",
        "callback_id": "report_option_samsunglife",
        "title": {"type": "plain_text", "text": "삼성생명 AI 리포트"},
        "private_metadata": channel_metadata,
        "submit": {"type": "plain_text", "text": "확인"},
        "close": {"type": "plain_text", "text": "취소"},
        "blocks": [
            {
                "type": "input",
                "block_id": "date_picker_block_report_date",
                "element": {
                    "type": "datepicker",
                    "action_id": "rd_date_input",
                    "initial_date": today,
                    "placeholder": {"type": "plain_text", "text": "리포트 일자를 선택하세요. (RD 파일 기준)"},
                },
                "label": {"type": "plain_text", "text": "리포트 일자 (RD 파일 기준)"},
            },
            {
                "type": "input",
                "block_id": "date_picker_block_cur_start",
                "element": {
                    "type": "datepicker",
                    "action_id": "cur_start_input",
                    "initial_date": cur_start,
                    "placeholder": {"type": "plain_text", "text": "리포트 기준일자 시작일을 선택하세요."},
                },
                "label": {"type": "plain_text", "text": "리포트 기준일자 시작일"},
            },
            {
                "type": "input",
                "block_id": "date_picker_block_cur_end",
                "element": {
                    "type": "datepicker",
                    "action_id": "cur_end_input",
                    "initial_date": cur_end,
                    "placeholder": {"type": "plain_text", "text": "리포트 기준일자 종료일을 선택하세요."},
                },
                "label": {"type": "plain_text", "text": "리포트 기준일자 종료일"},
            },
            {
                "type": "input",
                "block_id": "date_picker_block_pre_start",
                "element": {
                    "type": "datepicker",
                    "action_id": "pre_start_input",
                    "initial_date": pre_start,
                    "placeholder": {"type": "plain_text", "text": "리포트 비교일자 시작일을 선택하세요."},
                },
                "label": {"type": "plain_text", "text": "리포트 비교일자 시작일"},
            },
            {
                "type": "input",
                "block_id": "date_picker_block_pre_end",
                "element": {
                    "type": "datepicker",
                    "action_id": "pre_end_input",
                    "initial_date": pre_end,
                    "placeholder": {"type": "plain_text", "text": "리포트 비교일자 종료일을 선택하세요."},
                },
                "label": {"type": "plain_text", "text": "리포트 비교일자 종료일"},
            },
        ],
    }

    try:
        client.views_open(trigger_id=trigger_id, view=modal_view)
        return Response(content="", status_code=200)
    except Exception as e:
        raise ServerError(e)


def get_report_comment_input_samsunglife(action_payload, background_tasks: BackgroundTasks):

    client = get_slack_client()
    private_metadata = json.loads(action_payload["view"]["private_metadata"])
    channel_id = private_metadata.get("channel_id")
    thread_ts = private_metadata.get("thread_ts")
    state_values = action_payload["view"]["state"]["values"]
    rd_date = state_values["date_picker_block_report_date"]["rd_date_input"]["selected_date"]
    cur_start = state_values["date_picker_block_cur_start"]["cur_start_input"]["selected_date"]
    cur_end = state_values["date_picker_block_cur_end"]["cur_end_input"]["selected_date"]
    pre_start = state_values["date_picker_block_pre_start"]["pre_start_input"]["selected_date"]
    pre_end = state_values["date_picker_block_pre_end"]["pre_end_input"]["selected_date"]

    logger.info(f"\n리포트 기준일자: {cur_start} ~ {cur_end}\n리포트 비교일자: {pre_start} ~ {pre_end}\n")
    client.chat_postMessage(
        channel=channel_id,
        thread_ts=thread_ts,
        text=f"리포트 생성 중입니다.\n*[리포트 구분]* 삼성생명\n*[리포트 일자]* {rd_date}\n*[기준 기간]* {cur_start} ~ {cur_end}\n*[비교 기간]* {pre_start} ~ {pre_end}",
    )

    report_option = {
        "report_date": {
            "rd_date": rd_date,
            "cur_start": cur_start,
            "cur_end": cur_end,
            "pre_start": pre_start,
            "pre_end": pre_end,
        },
        "channel_id": channel_id,
        "thread_ts": thread_ts,
    }

    background_tasks.add_task(generate_report_comment, report_option=report_option)
    return {"response_action": "clear"}
