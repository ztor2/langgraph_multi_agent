import json

from fastapi import APIRouter, Request
from slack_sdk import WebClient
from starlette.background import BackgroundTasks
from starlette.responses import Response

from api.common.config.setting import get_slack_key
from api.common.error.exception import BadRequestError
from api.common.util.logger import log_exception, setup_logger

# from api.core.adcopy_generation.generator import save_bad_copy, save_good_copy
from api.handler.slack.adcopy_generation import (
    create_bad_copy_reason_modal_view,
    save_adcopy_modal_view,
    slack_adcopy_generator,
)
from api.handler.slack.adcopy_review.denps import open_denps_review_modal, submit_denps_review_file
from api.handler.slack.adcopy_review.samsungsec import samsungsec_guidance_check
from api.handler.slack.document_processing.pdf_extraction import (
    open_document_processing_modal,
    submit_file_upload_modal,
    submit_spreadsheet_input_modal,
)
from api.handler.slack.jira_automation.handler import (
    handle_category_select_action,
    handle_jira_request_command,
    handle_jira_request_submission,
    handle_jira_step1_submission,
    handle_story_select_action,
)
from api.handler.slack.madbot.madbot import call_madbot
from api.handler.slack.report_comment.samsungfire import (
    call_report_comment_samsungfire_d1,
    call_report_comment_samsungfire_d4,
    get_report_comment_input_samsungfire,
)
from api.handler.slack.report_comment.samsunglife import (
    call_report_comment_samsunglife,
    get_report_comment_input_samsunglife,
)

logger = setup_logger(__name__)


router = APIRouter()


@router.post("")
async def _post_call_madbot(message: dict, background_tasks: BackgroundTasks):

    if message.get("challenge"):
        return message.get("challenge")

    event = message.get("event", {})
    event_type = event.get("type")

    # 봇이 보낸 메시지는 무시
    if event.get("bot_id"):
        return Response("ok", headers={"x-slack-no-retry": "1"})

    if event_type == "message" and "message" in event:
        if event["message"].get("bot_id"):
            return Response("ok", headers={"x-slack-no-retry": "1"})
        if not event["message"].get("text") and not event["message"].get("files"):
            return Response("ok", headers={"x-slack-no-retry": "1"})

    # 작업 시작
    if event_type == "app_mention":
        background_tasks.add_task(call_madbot, message)
        return Response("ok", headers={"x-slack-no-retry": "1"})

    if event_type == "message" and event.get("channel_type") == "im":
        background_tasks.add_task(call_madbot, message)
        return Response("ok", headers={"x-slack-no-retry": "1"})

    return Response("ok", headers={"x-slack-no-retry": "1"})


@router.post("/report_comment_samsungfire_d1")
async def _post_report_comment_samsungfire_d1(request: Request):

    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    return call_report_comment_samsungfire_d1(form, trigger_id, channel_id)


@router.post("/report_comment_samsungfire_d4")
async def _post_report_comment_samsungfire(request: Request):

    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    return call_report_comment_samsungfire_d4(form, trigger_id, channel_id)


@router.post("/report_comment_samsunglife")
async def _post_report_comment_samsunglife(request: Request):

    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    return call_report_comment_samsunglife(form, trigger_id, channel_id)


@router.post("/adcopy_generation")
async def _post_adcopy_generation(request: Request, background_tasks: BackgroundTasks):

    slack_message = await request.form()
    channel_id = slack_message.get("channel_id")

    background_tasks.add_task(slack_adcopy_generator, slack_message, channel_id)
    return Response(content="", status_code=200)


@router.post("/samsungsec_guidance_check")
async def _post_samsungsec_guidance_check(request: Request, background_tasks: BackgroundTasks):

    slack_message = await request.form()
    channel_id = slack_message.get("channel_id")

    background_tasks.add_task(samsungsec_guidance_check, slack_message, channel_id)
    return Response(content="", status_code=200)


@router.post("/upload_review_file_denps")
async def _post_upload_review_file_denps(request: Request):
    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    return open_denps_review_modal(form, trigger_id, channel_id)


@router.post("/pdf_file_conversion")
async def _post_pdf_file_conversion(request: Request):
    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    return open_document_processing_modal(form, trigger_id, channel_id)


@router.post("/jira_request")
async def _post_jira_request(request: Request):
    form = await request.form()
    trigger_id = form.get("trigger_id")
    channel_id = form.get("channel_id")

    handle_jira_request_command(form, trigger_id, channel_id)
    return Response(content="", status_code=200)


@router.post("/actions")
@log_exception(logger)
async def _post_actions(request: Request, background_tasks: BackgroundTasks):

    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    form = await request.form()
    payload = form.get("payload")
    if not payload:
        raise BadRequestError("No payload found")
    if type(payload) != str:
        raise BadRequestError("Payload is not a string")

    action_payload = json.loads(payload)
    event_type = action_payload.get("type")
    trigger_id = action_payload.get("trigger_id")
    channel = action_payload.get("channel")

    if event_type == "block_actions":
        actions = action_payload.get("actions", [])

        # 지라 자동화 dispatch_action 처리 (카테고리/스토리 선택)
        for action in actions:
            action_id = action.get("action_id")
            if action_id == "category_select":
                # 카테고리 선택 시 스토리 목록 동적 업데이트 (백그라운드 처리로 빠른 응답)
                background_tasks.add_task(handle_category_select_action, action_payload, client)
                return Response(content="", status_code=200)
            elif action_id == "story_select":
                # 스토리 선택 시 working_days 안내 메시지 업데이트 (백그라운드 처리)
                background_tasks.add_task(handle_story_select_action, action_payload, client)
                return Response(content="", status_code=200)

        # 일반 block_actions 처리
        response_messages = []
        for action in actions:
            action_id = action.get("action_id")
            action_value = action.get("value")
            try:
                parsed_data = json.loads(action_value)
                logger.info(f"Parsed action payload: {parsed_data}")
            except Exception:
                response_messages.append(f"Error: Invalid JSON format in action value")
                continue
            # if action_id == "adcopy_good":
            #     campaign = parsed_data.get("campaign")
            #     ad_copy = parsed_data.get("ad_copy")
            #     if not campaign or not ad_copy:
            #         logger.warning(f"Missing required data for good copy: campaign={campaign}, ad_copy={ad_copy}")
            #         continue
            #     background_tasks.add_task(save_good_copy, campaign, ad_copy)
            #     logger.info(f"Successfully saved good copy for campaign: {campaign}")
            #     if trigger_id:
            #         client.views_open(trigger_id=trigger_id, view=save_adcopy_modal_view(ad_copy))
            #     else:
            #         logger.error("Missing trigger_id, cannot open modal view")
            #     response_messages.append(f"adcopy_good: {action_value}")
            # elif action_id == "adcopy_bad":
            #     campaign = parsed_data.get("campaign")
            #     ad_copy = parsed_data.get("ad_copy")
            #     if not campaign or not ad_copy:
            #         logger.warning(f"Missing required data for bad copy: campaign={campaign}, ad_copy={ad_copy}")
            #         continue
            #     channel_metadata = json.dumps({"channel_id": channel, "campaign": campaign, "ad_copy": ad_copy})
            #     client.views_open(
            #         trigger_id=trigger_id, view=create_bad_copy_reason_modal_view(channel_metadata, ad_copy)
            #     )
            #     logger.info(f"Successfully opened bad copy reason modal for campaign: {campaign}")
            if action_id == "start_pdf_conversion":
                action = parsed_data.get("action")
                if action == "open_pdf_conversion_modal":
                    # PDF 변환 모달 열기
                    form_data = {"trigger_id": trigger_id, "channel_id": parsed_data.get("channel_id")}
                    thread_ts = parsed_data.get("thread_ts")
                    open_document_processing_modal(form_data, trigger_id, parsed_data.get("channel_id"), thread_ts)
                    logger.info("Successfully opened PDF conversion modal")
                    response_messages.append("PDF conversion modal opened")
                else:
                    logger.error(f"Unknown PDF conversion action: {action}")
                    response_messages.append(f"Unknown PDF conversion action: {action}")
            elif action_id == "retry_workflow":
                action = parsed_data.get("action")
                if action == "retry_workflow":
                    # 재시도 요청 처리
                    channel_id = parsed_data.get("channel")
                    thread_ts = parsed_data.get("thread_ts")
                    user_message = parsed_data.get("user_message")
                    ts = parsed_data.get("ts") + "-rtr"
                    client_msg_id = parsed_data.get("client_msg_id") + "-rtr"

                    retry_event = {
                        "channel": channel_id,
                        "thread_ts": thread_ts,
                        "ts": ts,
                        "client_msg_id": client_msg_id,
                        "text": user_message,
                        "user": action_payload.get("user", {}).get("id"),
                        "is_retry": True,  # 재시도 플래그 설정
                    }
                    retry_message = {"event": retry_event}
                    background_tasks.add_task(call_madbot, retry_message)

                    logger.info(f"Retry workflow started for message: {user_message}")
                    response_messages.append("재시도 워크플로우가 시작되었습니다.")
                else:
                    logger.error(f"Unknown retry action: {action}")
                    response_messages.append(f"Unknown retry action: {action}")
            else:
                logger.error(f"Unknown {event_type} action type: {action_id}")
                response_messages.append(f"Unknown {event_type} action type: {action_id}")
        return Response(content="\n".join(response_messages), status_code=200)

    elif event_type == "view_submission":
        callback_id = action_payload["view"]["callback_id"]
        logger.info(f"[view_submission] callback_id: {callback_id}")
        if callback_id == "report_option_samsungfire":
            return get_report_comment_input_samsungfire(action_payload, background_tasks)
        elif callback_id == "report_option_samsunglife":
            return get_report_comment_input_samsunglife(action_payload, background_tasks)

        # elif callback_id == "bad_copy_reason_modal":
        #     private_metadata = json.loads(action_payload["view"]["private_metadata"])
        #     campaign = private_metadata.get("campaign")
        #     ad_copy = private_metadata.get("ad_copy")
        #     reason = action_payload["view"]["state"]["values"]["bad_copy_reason_block"]["bad_copy_reason_input"][
        #         "value"
        #     ]
        #     background_tasks.add_task(save_bad_copy, campaign, ad_copy, reason)
        #     client.views_open(trigger_id=trigger_id, view=save_adcopy_modal_view(ad_copy))
        #     logger.info(f"Successfully saved bad copy for campaign: {campaign}")
        #     return {"response_action": "clear"}

        elif callback_id == "denps_review_file_modal":
            return submit_denps_review_file(action_payload, background_tasks)
        elif callback_id == "spreadsheet_input_modal":
            return submit_spreadsheet_input_modal(action_payload, background_tasks)
        elif callback_id == "pdf_conversion_file_modal":
            return submit_file_upload_modal(action_payload, background_tasks)
        elif callback_id == "step1_submit":
            return handle_jira_step1_submission(action_payload, client)
        elif callback_id == "submit_jira_request":
            background_tasks.add_task(handle_jira_request_submission, action_payload, client)
            return {"response_action": "clear"}
        else:
            logger.info(f"알 수 없는 콜백 타입: {callback_id}")
            return {"response_action": "errors", "errors": {"block_id": f"알 수 없는 콜백 타입: {callback_id}"}}

    elif event_type == "view_closed":
        return Response(content="작업이 취소되었습니다.", status_code=200)
    else:
        logger.info("알 수 없는 이벤트 타입입니다.")
        return Response(content="알 수 없는 이벤트 타입입니다.", status_code=200)
