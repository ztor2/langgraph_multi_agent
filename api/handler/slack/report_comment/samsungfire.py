import json
from datetime import datetime, timedelta

from slack_sdk import WebClient
from starlette.background import BackgroundTasks
from starlette.responses import Response

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.report_comment.samsungfire import config as C
from api.core.report_comment.samsungfire.generator import generate_report_comment

logger = setup_logger(__name__)


def get_slack_client():
    return WebClient(token=get_slack_key()["SLACK_TOKEN"])


def call_report_comment_samsungfire_d1(form, trigger_id, channel_id):
    client = get_slack_client()
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(form),
    )

    response = client.chat_postMessage(
        channel=channel_id,
        text="리포트 생성 기능을 실행합니다.",
    )
    thread_ts = response.get("ts")
    channel_metadata = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts})

    default_rd_date = datetime.now().strftime("%Y-%m-%d")
    cur_start, cur_end, pre_start, pre_end = C.Util.get_default_dates(report_date=default_rd_date, report_name="D1_10")
    cur_start, cur_end, pre_start, pre_end = (
        cur_start.strftime("%Y-%m-%d"),
        cur_end.strftime("%Y-%m-%d"),
        pre_start.strftime("%Y-%m-%d"),
        pre_end.strftime("%Y-%m-%d"),
    )

    modal_view = {
        "type": "modal",
        "callback_id": "report_option_samsungfire",
        "title": {"type": "plain_text", "text": "삼성화재 AI 리포트 - D1"},
        "private_metadata": channel_metadata,
        "submit": {"type": "plain_text", "text": "확인"},
        "close": {"type": "plain_text", "text": "취소"},
        "blocks": [
            {
                "type": "input",
                "block_id": "dropdown_block",
                "element": {
                    "type": "static_select",
                    "action_id": "dropdown_input",
                    "placeholder": {"type": "plain_text", "text": "리포트 타입을 선택하세요."},
                    "initial_option": {"text": {"type": "plain_text", "text": "D1_10"}, "value": "D1_10"},
                    "options": [
                        {"text": {"type": "plain_text", "text": "D1_10"}, "value": "D1_10"},
                        {"text": {"type": "plain_text", "text": "D1_15"}, "value": "D1_15"},
                    ],
                },
                "label": {"type": "plain_text", "text": "리포트 타입"},
            },
            {
                "type": "input",
                "block_id": "date_picker_block_report_date",
                "element": {
                    "type": "datepicker",
                    "action_id": "rd_date_input",
                    "initial_date": default_rd_date,
                    "placeholder": {"type": "plain_text", "text": "리포트 일자를 선택하세요."},
                },
                "label": {"type": "plain_text", "text": "리포트 일자"},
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


def call_report_comment_samsungfire_d4(form, trigger_id, channel_id):
    client = get_slack_client()
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(form),
    )

    response = client.chat_postMessage(
        channel=channel_id,
        text="리포트 생성 기능을 실행합니다.",
    )
    thread_ts = response.get("ts")
    channel_metadata = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts})

    default_rd_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    cur_start, cur_end, pre_start, pre_end = C.Util.get_default_dates(report_date=default_rd_date, report_name="D4")
    cur_start, cur_end, pre_start, pre_end = (
        cur_start.strftime("%Y-%m-%d"),
        cur_end.strftime("%Y-%m-%d"),
        pre_start.strftime("%Y-%m-%d"),
        pre_end.strftime("%Y-%m-%d"),
    )

    modal_view = {
        "type": "modal",
        "callback_id": "report_option_samsungfire",
        "title": {"type": "plain_text", "text": "삼성화재 AI 리포트 - D4"},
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
                    "initial_date": default_rd_date,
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


def get_report_comment_input_samsungfire(action_payload, background_tasks: BackgroundTasks):

    client = get_slack_client()
    private_metadata = json.loads(action_payload["view"]["private_metadata"])
    channel_id = private_metadata.get("channel_id")
    thread_ts = private_metadata.get("thread_ts")
    state_values = action_payload["view"]["state"]["values"]

    rd_date = state_values.get("date_picker_block_report_date").get("rd_date_input").get("selected_date")
    cur_start = state_values.get("date_picker_block_cur_start").get("cur_start_input").get("selected_date")
    cur_end = state_values.get("date_picker_block_cur_end").get("cur_end_input").get("selected_date")
    pre_start = state_values.get("date_picker_block_pre_start").get("pre_start_input").get("selected_date")
    pre_end = state_values.get("date_picker_block_pre_end").get("pre_end_input").get("selected_date")
    report_name = (
        state_values.get("dropdown_block", {}).get("dropdown_input", {}).get("selected_option", {}).get("value", "D4")
    )

    logger.info(f"\n리포트 일자: {rd_date} 리포트 종류: {report_name}\n")

    # D4 리포트의 경우 단가 기준월 정보 가져오기
    d4_price_period = None
    if report_name == "D4":
        try:
            _, d4_price_period = C.load_d4_price()
        except Exception as e:
            logger.warning(f"단가 기준월 로드 실패: {str(e)}")

    # Slack 메시지 구성
    message_text = f"리포트 생성 중입니다.\n*[리포트 구분]* 삼성화재 {report_name}\n*[리포트 일자]* {rd_date}\n*[기준 기간]* {cur_start} ~ {cur_end} \n*[비교 기간]* {pre_start} ~ {pre_end}"

    # D4 리포트인 경우 단가 기준월 추가
    if report_name == "D4" and d4_price_period:
        message_text += f"\n*[단가 기준월]* {d4_price_period}"

    client.chat_postMessage(
        channel=channel_id,
        thread_ts=thread_ts,
        text=message_text,
    )

    report_option = {
        "report_date": {
            "rd_date": rd_date,
            "cur_start": cur_start,
            "cur_end": cur_end,
            "pre_start": pre_start,
            "pre_end": pre_end,
        },
        "report_name": report_name,
        "channel_id": channel_id,
        "thread_ts": thread_ts,
    }

    background_tasks.add_task(generate_report_comment, report_option=report_option)
    return Response(content="", status_code=200)
