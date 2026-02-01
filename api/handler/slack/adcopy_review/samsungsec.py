import io

from slack_sdk import WebClient

from api.common.config.constant import SLACK_FORMAT_INSTRUCTION
from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.common.util.upstage_ocr import get_text_from_binary
from api.common.util.url import fetch_url_content
from api.core.prompt.samsung_guide import example_prompt, guidelines_prompt, image_guidelines_prompt
from api.core.provider.chat import chat_completion

logger = setup_logger(__name__)


async def samsungsec_guidance_check(slack_message: dict, channel_id: str):

    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])
    client.chat_postMessage(
        channel=get_config().PAYLOAD_LOG_CHANNEL,
        text=str(slack_message),
    )
    response = client.chat_postMessage(
        channel=channel_id,
        text="삼성증권 심의 가이드라인 검토 기능을 실행합니다.",
    )
    thread_ts = response.get("ts")
    text = slack_message.get("text")

    prompt = f"""아래 triple backticks 안에 있는 문장은 광고 문구입니다. 광고 심의 가이드라인과 적용 예시를 참고하여 다음 단계를 진행해주세요.

    
1단계: 광고 문구가 심의 가이드라인에 부합하는지 확인해주세요. 부합하면 "적합"이라고 출력하고, 2단계와 3단계는 진행하지 않습니다.

2단계: 광고 문구가 심의 가이드라인에 부합하지 않으면, 어떤 부분이 부적합한지 이유를 설명해주세요.

3단계: 광고 문구를 심의 가이드라인에 맞게 수정해주세요.

광고 문구:
'''{text}'''

적용 예시:
{example_prompt}

--------------------------------------
광고 심의 가이드라인:
{guidelines_prompt}
"""
    try:
        return_response = await chat_completion(user_message=prompt)
        client.chat_postMessage(
            channel=channel_id,
            text=return_response.content,
            thread_ts=thread_ts,
        )
    except Exception as e:
        logger.exception(e)
        raise ServerError(e)


async def validator_samsungsec(slack_client, channel: str, thread_ts: str):
    conversations_replies = slack_client.conversations_replies(channel=channel, ts=thread_ts)
    chat_history = conversations_replies.data.get("messages")
    messages = []
    available_file_types = ["png", "jpg", "jpeg", "pdf", "bmp", "tiff", "heic"]
    try:
        images_feedback = ""
        for i, history in enumerate(chat_history):
            role = "assistant" if "app_id" in history else "user"
            chat_text = history.get("text")
            if i == len(chat_history) - 1:
                chat_text_response = await chat_completion(
                    user_message=f"요청사항에서 삼성증권 광고 문구만 뽑아줘\n 요청사항: '''{chat_text}''' 답변에는 오직 삼성증권 광고문구만 있어야 돼",
                    add_instruction=SLACK_FORMAT_INSTRUCTION,
                )
                chat_text = chat_text_response.content
            if files := history.get("files", []):
                for file in files:
                    url = file.get("url_private")
                    file_name = file.get("name")
                    file_type = file_name.split(".")[-1]
                    if file_type in available_file_types:
                        file_content = await fetch_url_content(url, "binary")
                        file_content = io.BytesIO(file_content)
                        file_text = get_text_from_binary(file_content)
                        chat_text = f"{chat_text}\n{file_text}"
                        images_feedback_response = await chat_completion(
                            f"이미지를 분석하여, 아래 가이드라인을 잘 지키고 있는 지 확인하고(지켜지고 있는 가이드라인은 언급하지 않아도 돼), 만약 지키고 있지 않으면 어떻게 개선해야 하는지 알려줘. 잘 지킨 가이드라인은 알려주지 않아도 돼\n\n\n{image_guidelines_prompt}",
                            url,
                        )
                        images_feedback = images_feedback_response.content + "\n\n"
                    else:
                        chat_text = (
                            chat_text
                            + "\n 첨부한 파일이 분석할 수 없는 형식입니다. 분석할 수 있는 파일 형식은 png/jpg/jpeg/pdf/bmp/tiff/heic 입니다."
                        )
                        logger.warning(f"Failed - File type error, file type: {file_type}")
            if i == len(chat_history) - 1:
                chat_text = f"""아래 triple backticks 안에 있는 문장은 광고 문구입니다. 광고 심의 가이드라인과 적용 예시를 참고하여 다음 단계를 진행해주세요.

1단계: 광고 문구가 심의 가이드라인에 부합하는지 확인해주세요. 부합하면 "적합"이라고 출력하고, 2단계와 3단계는 진행하지 않습니다.

2단계: 광고 문구가 심의 가이드라인에 부합하지 않으면, 어떤 부분이 부적합한지 이유를 설명해주세요.

3단계: 광고 문구를 심의 가이드라인에 맞게 수정해주세요.

광고 문구:
'''{chat_text}'''

적용 예시:
{example_prompt}

--------------------------------------
광고 심의 가이드라인:
{guidelines_prompt}
"""
            msg = {"idx": str(i), "role": role, "content": chat_text if chat_text is not None else None}
            if role == "assistant":
                msg["bot_id"] = history.get("bot_id", None)
            else:
                msg["user_id"] = history.get("user", None)
            messages.append(msg)
        result_response = await chat_completion(chat_history=messages, user_message=chat_text)
        result_text = result_response.content + "\n\n아래는 이미지를 검토한 피드백입니다.\n\n" + images_feedback

    except Exception as e:
        logger.exception(e)
        raise ServerError(e)

    return result_text
