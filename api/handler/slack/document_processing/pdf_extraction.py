import json

from fastapi import Response
from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import BadRequestError, ServerError
from api.common.util.logger import setup_logger
from api.core.document_processing.extractor import document_processing_agent

logger = setup_logger(__name__)


def open_document_processing_modal(form, trigger_id, channel_id, thread_ts=None):
    """
    PDF 파일 변환 모달 함수
    """
    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(form),
    )

    # thread_ts가 전달되지 않은 경우에만 새로운 메시지 생성
    if not thread_ts:
        response = client.chat_postMessage(
            channel=channel_id,
            text="📄 PDF 파일 변환 솔루션",
        )
        thread_ts = response.get("ts")

    channel_metadata = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts})
    logger.info(f"channel_metadata: {channel_metadata}")

    # PDF 파일 업로드 모달 (첫 번째 뷰)
    file_upload_modal = {
        "type": "modal",
        "callback_id": "pdf_conversion_file_modal",
        "title": {"type": "plain_text", "text": "PDF 변환 솔루션", "emoji": True},
        "private_metadata": channel_metadata,
        "submit": {"type": "plain_text", "text": "다음", "emoji": True},
        "close": {"type": "plain_text", "text": "취소", "emoji": True},
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "✅ 파일 첨부 및 옵션 설정",
                },
            },
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "plain_text",
                        "text": "변환할 PDF 파일을 업로드해 주세요\n파일은 최대 10개까지 업로드할 수 있고 파일 1개당 최대 10MB까지 가능해요!",
                        "emoji": True,
                    }
                ],
            },
            {
                "type": "input",
                "block_id": "file_upload_block",
                "label": {"type": "plain_text", "text": "(필수) PDF 파일 업로드", "emoji": True},
                "element": {"type": "file_input", "action_id": "file_input", "filetypes": ["pdf"], "max_files": 10},
            },
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "plain_text",
                        "text": "파일 내 특정 문구를 기준으로 섹션을 구분하고 싶다면,\n아래 입력란에 구분 문구를 작성해 주세요",
                        "emoji": True,
                    }
                ],
            },
            {
                "type": "input",
                "block_id": "section_separator_block",
                "optional": True,
                "element": {
                    "type": "plain_text_input",
                    "action_id": "section_separator_input",
                    "initial_value": "예 : 심의 완료 문구",
                },
                "label": {"type": "plain_text", "text": "섹션 구분 문구", "emoji": True},
            },
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "plain_text",
                        "text": "표지 혹은 마지막 장표를 변환 대상에서 제외하려면,\n아래 옵션 중 하나를 선택해 주세요",
                        "emoji": True,
                    }
                ],
            },
            {
                "type": "input",
                "block_id": "page_option_block",
                "optional": True,
                "element": {
                    "type": "static_select",
                    "placeholder": {"type": "plain_text", "text": "제외할 페이지 선택", "emoji": True},
                    "options": [
                        {
                            "text": {"type": "plain_text", "text": "첫번째 페이지", "emoji": True},
                            "value": "first",
                        },
                        {"text": {"type": "plain_text", "text": "마지막 페이지", "emoji": True}, "value": "last"},
                        {
                            "text": {"type": "plain_text", "text": "첫번째와 마지막페이지", "emoji": True},
                            "value": "both",
                        },
                    ],
                    "action_id": "page_option_input",
                },
                "label": {"type": "plain_text", "text": "제외 페이지", "emoji": True},
            },
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "plain_text",
                        "text": "변환 대상에서 제외할 문구가 있다면, 아래에 입력해 주세요\n만약 여러 문구가 있다면 쉼표(,)로 구분해 주시면 돼요",
                        "emoji": True,
                    }
                ],
            },
            {
                "type": "input",
                "block_id": "excluded_text_block",
                "optional": True,
                "element": {
                    "type": "plain_text_input",
                    "initial_value": "예 : 이 파일은 심의 완료된 파일입니다.",
                    "action_id": "excluded_text_input",
                },
                "label": {"type": "plain_text", "text": "제외 문구", "emoji": True},
            },
        ],
    }

    try:
        client.views_open(trigger_id=trigger_id, view=file_upload_modal)
        logger.info(f"PDF file upload modal opened successfully")
        return Response(content="", status_code=200)
    except Exception as e:
        logger.error(f"Failed to open modal: {str(e)}")
        raise ServerError(f"Failed to open modal: {str(e)}")


def submit_file_upload_modal(action_payload, background_tasks):
    """
    PDF 파일 업로드 모달 제출 처리 함수
    """
    try:
        logger.info(f"submit_file_upload_modal: {action_payload}")

        # 업로드된 파일 정보 가져오기
        uploaded_files = action_payload["view"]["state"]["values"]["file_upload_block"]["file_input"]["files"]
        logger.info(f"Uploaded files count: {len(uploaded_files)}")

        # 파일 업로드 검증
        if not uploaded_files:
            raise BadRequestError("PDF file upload failed. Please try again.")

        # 옵션 설정값들 가져오기
        section_separator = None
        if action_payload["view"]["state"]["values"].get("section_separator_block"):
            section_separator = (
                action_payload["view"]["state"]["values"]
                .get("section_separator_block", {})
                .get("section_separator_input", {})
                .get("value", "")
            )
            if not section_separator or not section_separator.strip():
                section_separator = None
            else:
                section_separator = section_separator.strip()

        exclude_option = None
        if action_payload["view"]["state"]["values"].get("page_option_block"):
            page_option_data = (
                action_payload["view"]["state"]["values"].get("page_option_block", {}).get("page_option_input", {})
            )
            exclude_option = (
                page_option_data.get("selected_option", {}).get("value")
                if page_option_data.get("selected_option")
                else None
            )

        excluded_text = None
        if action_payload["view"]["state"]["values"].get("excluded_text_block"):
            excluded_text = (
                action_payload["view"]["state"]["values"]
                .get("excluded_text_block", {})
                .get("excluded_text_input", {})
                .get("value", "")
            )

        excluded_texts = None
        if excluded_text and excluded_text.strip():
            excluded_texts = [text.strip() for text in excluded_text.split(",") if text.strip()]

        # 채널 정보 가져오기
        channel_metadata = json.loads(action_payload["view"]["private_metadata"])

        # 입력 정보를 private_metadata에 추가 (파일 정보는 최소한만 포함)
        file_info_list = []
        for file_info in uploaded_files:
            file_info_list.append({"name": file_info["name"], "url_private": file_info["url_private"]})

        channel_metadata["uploaded_files"] = file_info_list
        channel_metadata["section_separator"] = section_separator
        channel_metadata["exclude_option"] = exclude_option
        channel_metadata["excluded_texts"] = excluded_texts

        try:
            updated_metadata = json.dumps(channel_metadata)
            logger.info(f"updated_metadata length: {len(updated_metadata)}")
        except Exception as json_error:
            logger.error(f"JSON serialization error: {json_error}")
            raise ServerError("Data processing error occurred. Please try again.")

        # 두 번째 모달 (구글 스프레드시트 정보 입력)
        spreadsheet_input_modal = {
            "type": "modal",
            "callback_id": "spreadsheet_input_modal",
            "title": {"type": "plain_text", "text": "PDF 변환 솔루션", "emoji": True},
            "private_metadata": updated_metadata,
            "submit": {"type": "plain_text", "text": "실행", "emoji": True},
            "close": {"type": "plain_text", "text": "취소", "emoji": True},
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "✅ 구글 스프레드시트 정보 입력",
                    },
                },
                {"type": "divider"},
                {
                    "type": "context",
                    "elements": [
                        {
                            "type": "plain_text",
                            "text": "데이터를 저장할 시트의 URL을 입력해 주세요\n시트엔 반드시 아래 서비스 계정이 편집자로 등록되어 있어야 해요\n\ngen-ai@dataconsulting-imagen2-test.iam.gserviceaccount.com",
                            "emoji": True,
                        }
                    ],
                },
                {
                    "type": "input",
                    "block_id": "spreadsheet_path_block",
                    "element": {
                        "type": "plain_text_input",
                        "action_id": "spreadsheet_path_input",
                    },
                    "label": {"type": "plain_text", "text": "(필수) 스프레드시트 URL", "emoji": True},
                },
                {"type": "divider"},
                {
                    "type": "context",
                    "elements": [
                        {
                            "type": "plain_text",
                            "text": "마지막으로 데이터가 적재될 시트명을 입력해 주세요\n시트명 입력 후 실행 버튼을 누르면 변환이 시작돼요!",
                            "emoji": True,
                        }
                    ],
                },
                {
                    "type": "input",
                    "block_id": "sheet_name_block",
                    "element": {
                        "type": "plain_text_input",
                        "action_id": "sheet_name_input",
                        "initial_value": "예 : 시트1",
                    },
                    "label": {"type": "plain_text", "text": "(필수) 스프레드시트명", "emoji": True},
                },
            ],
        }
        logger.info(f"spreadsheet_input_modal: {spreadsheet_input_modal}")
        # 새로운 뷰를 스택에 추가
        return {"response_action": "push", "view": spreadsheet_input_modal}

    except BadRequestError as e:
        logger.error(f"BadRequestError in file upload modal: {str(e)}")
        raise
    except Exception as e:
        logger.exception(f"Error occurred while processing file upload modal: {str(e)}")
        raise ServerError("Error occurred while processing file upload. Please try again.")


def submit_spreadsheet_input_modal(action_payload, background_tasks):
    """
    구글 스프레드시트 및 시트명 입력 모달 제출 처리 함수
    """
    try:
        logger.info(f"submit_spreadsheet_input_modal: {action_payload}")

        # 입력된 값들 가져오기
        spreadsheet_path = action_payload["view"]["state"]["values"]["spreadsheet_path_block"][
            "spreadsheet_path_input"
        ]["value"]
        sheet_name = action_payload["view"]["state"]["values"]["sheet_name_block"]["sheet_name_input"]["value"]

        # 입력값 검증
        if not spreadsheet_path.strip() or not sheet_name.strip():
            missing_fields = []
            if not spreadsheet_path.strip():
                missing_fields.append("구글 스프레드시트 URL")
            if not sheet_name.strip():
                missing_fields.append("시트명")
            raise BadRequestError(f"필수 입력값이 누락되었습니다: {', '.join(missing_fields)}")

        # 첫 번째 모달에서 저장된 정보들 가져오기
        try:
            channel_metadata = json.loads(action_payload["view"]["private_metadata"])
        except Exception as json_error:
            logger.error(f"JSON parsing error: {json_error}")
            raise BadRequestError("Data processing error occurred. Please try again.")

        uploaded_files = channel_metadata.get("uploaded_files", [])
        section_separator = channel_metadata.get("section_separator")
        exclude_option = channel_metadata.get("exclude_option")
        excluded_texts = channel_metadata.get("excluded_texts")

        # 채널 정보 가져오기
        channel_id = channel_metadata.get("channel_id")
        thread_ts = channel_metadata.get("thread_ts")

        if not channel_id or not thread_ts:
            raise BadRequestError("Channel information is missing. Please try again.")

        # 파일 정보를 리스트로 수집 (이미 올바른 형태로 저장되어 있음)
        file_info_list = []
        for file_info in uploaded_files:
            file_info_list.append({"file_name": file_info["name"], "url_private": file_info["url_private"]})

        logger.info(f"Collected {len(file_info_list)} files for processing")

        # 모든 파일을 순차적으로 처리하는 백그라운드 태스크 생성
        background_tasks.add_task(
            document_processing_agent,
            file_info_list=file_info_list,
            spreadsheet_path=spreadsheet_path,
            sheet_name=sheet_name,
            channel_id=channel_id,
            thread_ts=thread_ts,
            section_separator=section_separator,
            exclude_option=exclude_option,
            excluded_texts=excluded_texts,
        )

        logger.info(f"Background task added for PDF processing: {len(file_info_list)} files")

        # 성공 시 모달 닫기
        return {"response_action": "clear"}

    except BadRequestError as e:
        logger.error(f"BadRequestError in spreadsheet input modal: {str(e)}")
        raise
    except Exception as e:
        logger.exception(f"Error occurred while processing spreadsheet input modal: {str(e)}")
        raise ServerError("Error occurred while processing spreadsheet input. Please try again.")
