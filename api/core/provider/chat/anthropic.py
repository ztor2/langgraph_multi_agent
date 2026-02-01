import json
from typing import Any, Dict, Union

import anthropic
from anthropic import AsyncAnthropic

from api.common.config.constant import ANTHROPIC_SYSTEM_INSTRUCTION
from api.common.config.setting import get_common_key
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import log_core, setup_logger
from api.core.provider.chat.schema import ChatResponse

logger = setup_logger(__name__)


def validate_chat_input(chat_completion_kwargs: Dict[str, Any]) -> None:
    """입력 검증"""
    user_message = chat_completion_kwargs.get("user_message")
    if not user_message or not user_message.strip():
        raise ClientError("user_message는 빈 문자열일 수 없습니다")

    model = chat_completion_kwargs.get("model")
    if not model or not model.strip():
        raise ClientError("model은 빈 문자열일 수 없습니다")


@log_core("chat")
async def anthropic_chat_completion(chat_completion_kwargs: Dict[str, Any]) -> Union[str, Dict[str, Any]]:

    validate_chat_input(chat_completion_kwargs)
    client = AsyncAnthropic(api_key=get_common_key()["ANTHROPIC_API_KEY"])

    # 시스템 프롬프트
    anthropic_system_instruction = ANTHROPIC_SYSTEM_INSTRUCTION
    if chat_completion_kwargs.get("add_instruction"):
        anthropic_system_instruction += "\n\n[User's instruction]\n" + chat_completion_kwargs.get("add_instruction")
    if chat_completion_kwargs.get("custom_instruction"):
        anthropic_system_instruction = chat_completion_kwargs.get("custom_instruction")

    if chat_completion_kwargs.get("structured_output"):
        anthropic_system_instruction += "\n\nPlease respond with valid JSON format."

    messages = []

    # 대화 기록
    if chat_completion_kwargs.get("chat_history"):
        chat_history = sorted(chat_completion_kwargs.get("chat_history"), key=lambda x: int(x.get("idx", 0)))
        for chat in chat_history:
            if chat.get("role") == "user":
                messages.append({"role": "user", "content": chat.get("content", "")})
            elif chat.get("role") == "assistant":
                messages.append({"role": "assistant", "content": chat.get("content", "")})
            else:
                messages.append({"role": "user", "content": chat.get("content", "")})

    user_content = []

    # 이미지 입력
    if chat_completion_kwargs.get("image_input"):
        image_input = chat_completion_kwargs.get("image_input")

        if image_input.startswith("data:image/"):
            # base64 데이터 URL 처리 (범용성을 위한 추가 지원)
            import base64

            try:
                media_type, base64_data = image_input.split(",", 1)
                mime_type = media_type.split(":")[1].split(";")[0]
                user_content.append(
                    {"type": "image", "source": {"type": "base64", "media_type": mime_type, "data": base64_data}}
                )
            except (ValueError, IndexError) as e:
                logger.warning(f"Invalid base64 image format, falling back to URL: {e}")
                user_content.append({"type": "image", "source": {"type": "url", "url": image_input}})
        else:
            # 기존 HTTP/S3 URL 처리 (기본 동작)
            user_content.append({"type": "image", "source": {"type": "url", "url": image_input}})

    user_content.append({"type": "text", "text": chat_completion_kwargs.get("user_message")})

    messages.append({"role": "user", "content": user_content})

    # 기본 옵션
    anthropic_kwargs = {
        "model": chat_completion_kwargs.get("model"),
        "messages": messages,
        "max_tokens": 10000,
        "system": anthropic_system_instruction,
    }

    # 웹 검색
    if chat_completion_kwargs.get("web_search"):
        supported_models = [
            "claude-opus-4-20250514",
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-20250219",
            "claude-3-5-sonnet-latest",
            "claude-3-5-haiku-latest",
        ]

        model = chat_completion_kwargs.get("model")
        if model not in supported_models:
            anthropic_kwargs["model"] = "claude-sonnet-4-20250514"

        anthropic_kwargs["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]

    # 추론
    if chat_completion_kwargs.get("reasoning"):
        anthropic_kwargs["thinking"] = {
            "type": "enabled",
            "budget_tokens": 6000,
        }  # max_tokens must be greater than thinking budget tokens

    try:
        response = await client.messages.create(**anthropic_kwargs)
        logger.info(f"Anthropic API raw response: {response}")

        if chat_completion_kwargs.get("structured_output"):
            response_text = response.content[0].text

            # JSON을 코드 블록으로 감싼 경우 추출
            import re

            json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", response_text, re.DOTALL)
            if json_match:
                response_text = json_match.group(1)
            else:
                # 코드 블록이 없으면 그대로 파싱 시도
                json_match = re.search(r"(\{.*\})", response_text, re.DOTALL)
                if json_match:
                    response_text = json_match.group(1)

            response_text = response_text.strip()
            return json.loads(response_text)

        elif chat_completion_kwargs.get("web_search"):
            return ChatResponse(
                content=anthropic_extract_text_from_web_search(response), model=chat_completion_kwargs.get("model")
            )

        elif chat_completion_kwargs.get("reasoning"):
            return ChatResponse(
                content=anthropic_extract_text_from_reasoning(response), model=chat_completion_kwargs.get("model")
            )

        else:
            return ChatResponse(content=response.content[0].text, model=chat_completion_kwargs.get("model"))

    except Exception as e:
        logger.error(f"Error occurred while calling Anthropic API: {str(e)}")
        raise map_anthropic_error(e)


def anthropic_extract_text_from_web_search(message):
    items = []
    for block in message.content:
        if getattr(block, "type", None) == "text" and hasattr(block, "text"):
            text = block.text.strip()
            if getattr(block, "citations", None):
                cites = []
                for c in block.citations:
                    title = getattr(c, "title", "")
                    url = getattr(c, "url", "")
                    if title and url:
                        cites.append(f"[{title}]({url})")
                if cites:
                    text += "\n\n• 출처: " + ", ".join(cites)
            items.append(text)
    return "\n\n\n".join(items).replace("**", "*")


def anthropic_extract_text_from_reasoning(message):
    for block in message.content:
        if getattr(block, "type", None) == "text" and hasattr(block, "text"):
            return block.text.strip().replace("**", "*")
    return ""


BAD_REQUEST_ERRORS = (
    anthropic.NotFoundError,
    anthropic.UnprocessableEntityError,
)


def map_anthropic_error(e):
    """Anthropic API 에러를 ClientError 또는 ServerError로 매핑"""
    error_detail = f"Anthropic API 오류: {str(e)} (상세 로그 확인 필요)"

    if isinstance(e, BAD_REQUEST_ERRORS):
        logger.error(f"Anthropic API 클라이언트 오류: {str(e)}")
        return ClientError(error_detail)
    else:
        logger.error(f"Anthropic API 서버 오류: {str(e)}")
        return ServerError(error_detail)
