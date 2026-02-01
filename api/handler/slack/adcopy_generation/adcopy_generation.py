import json

from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.adcopy_generation import AdcopyRequest, generate_adcopy, get_customer_list
from api.core.provider.chat import chat_completion

# from api.core.prompt.tech_question import question_and_answer_prompt

logger = setup_logger(__name__)


async def slack_adcopy_generator(slack_message: dict, channel_id: str):

    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(slack_message),
    )
    response = client.chat_postMessage(
        channel=channel_id,
        text="광고문구 생성중입니다. 5분 정도 소요될 수 있습니다.",
    )
    thread_ts = response.get("ts")

    try:
        conversations_replies = client.conversations_replies(channel=channel_id, ts=thread_ts)
        chat_history = (
            conversations_replies.data.get("messages")
            if conversations_replies.data and isinstance(conversations_replies.data, dict)
            else None
        )
    except Exception as e:
        client.chat_postMessage(
            channel=channel_id,
            text=f"오류가 발생했습니다: {str(e)}",
            thread_ts=thread_ts,
        )
        raise ServerError(e)

    campaign_list = await get_customer_list()
    campaigns = ", ".join(campaign_list)

    # gemini_messages = []
    # if chat_history:
    #     for i, chat in enumerate(chat_history, 1):
    #         content = chat.get("text")
    #         role = "gemini" if "app_id" in chat else "user"
    #         gemini_messages.append(f"{role}: {content}")
    #         if i == len(chat_history):
    #             gemini_messages.append("\n위 내용은 대화 기록(chat history)으로, 생성 작업에 참고:\n\n")
    #         gemini_messages.append(content)

    # after_prompt = f"아래는 이전에 받은 질문과 답변 기록들이야. step1. 우선 자체적으로 답변을 생각해보고, step2. 이후 이 질문과 답변도 참고해서 최종 답변을 상세하고 정확하게 만들어줘. \n\n{question_and_answer_prompt}"
    # gemini_message = "\n".join(gemini_messages) + after_prompt
    # thread_messages = gemini_message

    # adcopy_request_prompt = f"""
    # 요청 사항: {thread_messages}
    # 위의 요청사항을 바탕으로 광고 문구 생성을 위한 항목들을 JSON 형식으로 반환해줘.
    # campaign(광고주명) 리스트(다른 광고주명 추가하여도 됨): {campaigns}
    # """

    slack_message_text = slack_message.get("text")
    adcopy_request_prompt = f"""\n다음 내용은 사용자인 광고주의 광고문구 생성 요청이야: {slack_message_text}\n
    위의 요청사항 및 아래의 광고(campaign) 리스트를 바탕으로 광고문구 생성을 위해 필요한 입력 항목들을 지정된 schema model에 맞게 JSON 형식으로 반환해줘. 
    schema model 해당하는 항목이 사용자 입력에 없다면, 빈 값을 할당해.
    광고주(campaign) 리스트: {campaigns}\n"""

    try:
        adcopy_info_dict = await chat_completion(user_message=adcopy_request_prompt, structured_output=AdcopyRequest)
        thread_messages = f"\n사용자 요청: {slack_message_text}\n\n이전 대화 기록: {chat_history}\n"
        adcopy_info_dict["textInput"] = thread_messages
        copy_request = AdcopyRequest(**adcopy_info_dict)

        copy_response = await generate_adcopy(copy_request)
        generated_copies = copy_response.get("generated_copies", [])

        adcopy_message = ""
        if copy_request.campaign:
            adcopy_message += f"캠페인명: {copy_request.campaign}\n"
        if copy_request.urlInput:
            adcopy_message += f"광고 URL: {copy_request.urlInput}\n"
        else:
            adcopy_message += "카피 생성요청시 참고/광고할 URL도 같이 입력해주시면 카피 퀄리티가 올라갑니다.\n"
        adcopy_message += "생성된 광고 문구:\n\n"
        slack_blocks = []
        slack_blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": adcopy_message}})
        for i, copy_text in enumerate(generated_copies, 1):
            copy_text_strip = copy_text.strip().strip('"')
            # copy_value = json.dumps({"campaign": copy_request.campaign, "ad_copy": copy_text_strip})
            slack_blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"{i}. {copy_text_strip}"}})
        #     slack_blocks.append(
        #         {
        #             "type": "actions",
        #             "elements": [
        #                 {
        #                     "type": "button",
        #                     "text": {"type": "plain_text", "text": "좋아요"},
        #                     "value": copy_value,
        #                     "action_id": "adcopy_good",
        #                 },
        #                 {
        #                     "type": "button",
        #                     "text": {"type": "plain_text", "text": "싫어요"},
        #                     "value": copy_value,
        #                     "action_id": "adcopy_bad",
        #                 },
        #             ],
        #         }
        #     )

        # slack_blocks.append(
        #     {
        #         "type": "section",
        #         "text": {
        #             "type": "mrkdwn",
        #             "text": f"학습된 광고 카피 히스토리: <https://warm-lebkuchen-af235b.netlify.app/copy-history?campaign={copy_request.campaign}|URL>",
        #         },
        #     }
        # )
        client.chat_postMessage(
            channel=channel_id,
            blocks=slack_blocks,
            thread_ts=thread_ts,
        )
    except Exception as e:
        logger.exception(f"광고 문구 생성 중 오류가 발생했습니다: {str(e)}")
        client.chat_postMessage(
            channel=channel_id,
            text=f"광고 문구 생성 중 오류가 발생했습니다: {str(e)}",
            thread_ts=thread_ts,
        )


def create_bad_copy_reason_modal_view(private_metadata, ad_copy):
    modal_view = {
        "type": "modal",
        "callback_id": "bad_copy_reason_modal",
        "title": {"type": "plain_text", "text": "카피가 적합하지 않은 사유를 적어주세요"},
        "private_metadata": private_metadata,
        "submit": {"type": "plain_text", "text": "확인"},
        "close": {"type": "plain_text", "text": "취소"},
        "blocks": [
            {
                "type": "input",
                "block_id": "bad_copy_reason_block",
                "element": {
                    "type": "plain_text_input",
                    "action_id": "bad_copy_reason_input",
                    "placeholder": {"type": "plain_text", "text": "카피가 적합하지 않은 이유"},
                },
                "label": {"type": "plain_text", "text": f"{ad_copy} 부적합 사유"},
            }
        ],
    }
    return modal_view


def save_adcopy_modal_view(ad_copy):
    modal_view = {
        "title": {"type": "plain_text", "text": "광고 카피 저장 완료"},
        "type": "modal",
        "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": f"광고 카피 '{ad_copy}' 저장 완료"}}],
    }
    return modal_view
