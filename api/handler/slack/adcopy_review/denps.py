import json

from fastapi import HTTPException, Response
from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.adcopy_review import process_denps_review_file

logger = setup_logger(__name__)


def open_denps_review_modal(form, trigger_id, channel_id):
    """
    슬래시 커맨드로 실행되는 덴프스 심의필 처리 함수
    """
    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(form),
    )

    response = client.chat_postMessage(
        channel=channel_id,
        text="덴프스 심의필 파일 추가 모달이 열렸습니다.",
    )
    thread_ts = response.get("ts")
    channel_metadata = json.dumps({"channel_id": channel_id, "thread_ts": thread_ts})
    logger.info(f"channel_metadata: {channel_metadata}")

    modal_view = {
        "type": "modal",
        "callback_id": "denps_review_file_modal",
        "title": {"type": "plain_text", "text": "Denps 심의필 파일 추가", "emoji": True},
        "private_metadata": channel_metadata,
        "submit": {"type": "plain_text", "text": "Submit", "emoji": True},
        "close": {"type": "plain_text", "text": "Cancel", "emoji": True},
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "구글 스프레드시트명과 일치하는 상품명을 선택하고,\nDB에 추가가 필요한 심의 필 완료 파일(PDF)을 업로드해주세요.",
                },
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": "*상품명*"},
                "accessory": {
                    "type": "static_select",
                    "placeholder": {"type": "plain_text", "text": "상품명을 선택하세요", "emoji": True},
                    "options": [
                        {
                            "text": {"type": "plain_text", "text": "건강케어세트", "emoji": True},
                            "value": "건강케어세트",
                        },
                        {
                            "text": {"type": "plain_text", "text": "그린세라 위케어", "emoji": True},
                            "value": "그린세라 위케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "덴마크 단백질이야기", "emoji": True},
                            "value": "덴마크 단백질이야기",
                        },
                        {
                            "text": {"type": "plain_text", "text": "덴마크 유산균이야기", "emoji": True},
                            "value": "덴마크 유산균이야기",
                        },
                        {
                            "text": {"type": "plain_text", "text": "덴티케어 츄어블", "emoji": True},
                            "value": "덴티케어 츄어블",
                        },
                        {
                            "text": {"type": "plain_text", "text": "로디올라 스트레스케어", "emoji": True},
                            "value": "로디올라 스트레스케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "리포좀 비타민C", "emoji": True},
                            "value": "리포좀 비타민C",
                        },
                        {
                            "text": {"type": "plain_text", "text": "마그네슘 솔루션", "emoji": True},
                            "value": "마그네슘 솔루션",
                        },
                        {"text": {"type": "plain_text", "text": "밀크씨슬", "emoji": True}, "value": "밀크씨슬"},
                        {
                            "text": {"type": "plain_text", "text": "백수오 프리미엄 진", "emoji": True},
                            "value": "백수오 프리미엄 진",
                        },
                        {"text": {"type": "plain_text", "text": "베베D", "emoji": True}, "value": "베베D"},
                        {
                            "text": {"type": "plain_text", "text": "베타글루칸 면역채움", "emoji": True},
                            "value": "베타글루칸 면역채움",
                        },
                        {"text": {"type": "plain_text", "text": "복합구성", "emoji": True}, "value": "복합구성"},
                        {
                            "text": {"type": "plain_text", "text": "비오틴 밸런스", "emoji": True},
                            "value": "비오틴 밸런스",
                        },
                        {
                            "text": {"type": "plain_text", "text": "비타민C바이탈", "emoji": True},
                            "value": "비타민C바이탈",
                        },
                        {"text": {"type": "plain_text", "text": "세계1등자료", "emoji": True}, "value": "세계1등자료"},
                        {
                            "text": {"type": "plain_text", "text": "수면이야기 락티움", "emoji": True},
                            "value": "수면이야기 락티움",
                        },
                        {
                            "text": {"type": "plain_text", "text": "수면이야기 아쉬아간다", "emoji": True},
                            "value": "수면이야기 아쉬아간다",
                        },
                        {
                            "text": {"type": "plain_text", "text": "슬림핏 다이어트", "emoji": True},
                            "value": "슬림핏 다이어트",
                        },
                        {
                            "text": {"type": "plain_text", "text": "식물성알티지오메가3", "emoji": True},
                            "value": "식물성알티지오메가3",
                        },
                        {
                            "text": {"type": "plain_text", "text": "아연 이뮨케어", "emoji": True},
                            "value": "아연 이뮨케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "엠에스엠 관절케어", "emoji": True},
                            "value": "엠에스엠 관절케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "오메가3 아이케어", "emoji": True},
                            "value": "오메가3 아이케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "유산균 다이어트", "emoji": True},
                            "value": "유산균 다이어트",
                        },
                        {
                            "text": {"type": "plain_text", "text": "유산균 베이직", "emoji": True},
                            "value": "유산균 베이직",
                        },
                        {"text": {"type": "plain_text", "text": "유산균 우먼", "emoji": True}, "value": "유산균 우먼"},
                        {"text": {"type": "plain_text", "text": "유산균 키즈", "emoji": True}, "value": "유산균 키즈"},
                        {"text": {"type": "plain_text", "text": "유산균 프로", "emoji": True}, "value": "유산균 프로"},
                        {"text": {"type": "plain_text", "text": "이너씰 샷", "emoji": True}, "value": "이너씰 샷"},
                        {"text": {"type": "plain_text", "text": "이너씰C", "emoji": True}, "value": "이너씰C"},
                        {"text": {"type": "plain_text", "text": "철분 서포트", "emoji": True}, "value": "철분 서포트"},
                        {
                            "text": {"type": "plain_text", "text": "철분헤모케어", "emoji": True},
                            "value": "철분헤모케어",
                        },
                        {"text": {"type": "plain_text", "text": "츄어블", "emoji": True}, "value": "츄어블"},
                        {
                            "text": {"type": "plain_text", "text": "칼마디 본케어", "emoji": True},
                            "value": "칼마디 본케어",
                        },
                        {"text": {"type": "plain_text", "text": "칼슘본케어", "emoji": True}, "value": "칼슘본케어"},
                        {
                            "text": {"type": "plain_text", "text": "코큐텐 더블케어", "emoji": True},
                            "value": "코큐텐 더블케어",
                        },
                        {
                            "text": {"type": "plain_text", "text": "콜라겐 스킨부스터", "emoji": True},
                            "value": "콜라겐 스킨부스터",
                        },
                        {"text": {"type": "plain_text", "text": "키즈젤리", "emoji": True}, "value": "키즈젤리"},
                        {
                            "text": {"type": "plain_text", "text": "트루다이어트", "emoji": True},
                            "value": "트루다이어트",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민", "emoji": True},
                            "value": "트루바이타민",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 I", "emoji": True},
                            "value": "트루바이타민 I",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 X", "emoji": True},
                            "value": "트루바이타민 X",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 구미", "emoji": True},
                            "value": "트루바이타민 구미",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 부스터", "emoji": True},
                            "value": "트루바이타민 부스터",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 액티브", "emoji": True},
                            "value": "트루바이타민 액티브",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루바이타민 키즈", "emoji": True},
                            "value": "트루바이타민 키즈",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루식물성오메가900", "emoji": True},
                            "value": "트루식물성오메가900",
                        },
                        {
                            "text": {"type": "plain_text", "text": "트루오메가3키즈", "emoji": True},
                            "value": "트루오메가3키즈",
                        },
                        {
                            "text": {"type": "plain_text", "text": "포스파티딜세린", "emoji": True},
                            "value": "포스파티딜세린",
                        },
                        {
                            "text": {"type": "plain_text", "text": "프로액티브 쏘팔메토", "emoji": True},
                            "value": "프로액티브 쏘팔메토",
                        },
                        {
                            "text": {"type": "plain_text", "text": "프로틴바액티브", "emoji": True},
                            "value": "프로틴바액티브",
                        },
                        {
                            "text": {"type": "plain_text", "text": "프로바이오틱스 이뮨", "emoji": True},
                            "value": "프로바이오틱스 이뮨",
                        },
                        {
                            "text": {"type": "plain_text", "text": "혈당케어 슬림", "emoji": True},
                            "value": "혈당케어 슬림",
                        },
                        {
                            "text": {"type": "plain_text", "text": "혈당케어 프로", "emoji": True},
                            "value": "혈당케어 프로",
                        },
                        {
                            "text": {"type": "plain_text", "text": "활성엽산 서포트", "emoji": True},
                            "value": "활성엽산 서포트",
                        },
                        {"text": {"type": "plain_text", "text": "휘게클렌즈", "emoji": True}, "value": "휘게클렌즈"},
                        {
                            "text": {"type": "plain_text", "text": "식물성rT오메가3", "emoji": True},
                            "value": "식물성rT오메가3",
                        },
                        {
                            "text": {"type": "plain_text", "text": "크랜베리 우먼", "emoji": True},
                            "value": "크랜베리 우먼",
                        },
                    ],
                    "action_id": "product_name_input",
                },
            },
            {
                "type": "input",
                "block_id": "file_upload_block",
                "label": {"type": "plain_text", "text": "심의파일(PDF) 업로드", "emoji": True},
                "element": {"type": "file_input", "action_id": "file_input", "filetypes": ["pdf"], "max_files": 1},
            },
        ],
    }

    try:
        client.views_open(trigger_id=trigger_id, view=modal_view)
        logger.info(f"모달 열기 성공")
        return Response(content="", status_code=200)
    except Exception as e:
        logger.error(f"모달 열기 실패: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


def submit_denps_review_file(action_payload, background_tasks):
    try:
        # 업로드된 파일 가져오기
        logger.info(f"action_payload: {action_payload}")

        # 파일 정보 가져오기
        file_name = action_payload["view"]["state"]["values"]["file_upload_block"]["file_input"]["files"][0]["name"]
        url_private = action_payload["view"]["state"]["values"]["file_upload_block"]["file_input"]["files"][0][
            "url_private"
        ]
        product_name = action_payload["view"]["state"]["values"]["le6cQ"]["product_name_input"]["selected_option"][
            "value"
        ]

        # 채널 정보 가져오기
        channel_metadata = json.loads(action_payload["view"]["private_metadata"])
        channel_id = channel_metadata["channel_id"]
        thread_ts = channel_metadata["thread_ts"]

        # Slack 클라이언트 초기화
        client = WebClient(token=get_slack_key()["SLACK_TOKEN"])

        # 파일 처리를 백그라운드로 이동
        background_tasks.add_task(
            process_denps_review_file,
            file_name=file_name,
            product_name=product_name,
            client=client,
            channel_id=channel_id,
            thread_ts=thread_ts,
            url_private=url_private,
        )

        # 즉시 성공 메시지 전송
        client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text=f"*덴프스 심의필 파일 처리가 시작되었습니다.*\n\n*파일명:* {file_name}\n*상품명:* {product_name}\n\n처리가 완료되면 알려드리겠습니다.",
        )

        # 성공 시 모달 닫기
        return {"response_action": "clear"}

    except Exception as e:
        logger.exception(f"파일 처리 중 오류 발생: {str(e)}")
        raise ServerError(e)
