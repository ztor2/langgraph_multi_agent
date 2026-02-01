import json
from typing import Any, Dict, Union

from openai import AsyncOpenAI, _exceptions

from api.common.config.constant import OPENAI_SYSTEM_INSTRUCTION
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
async def openai_chat_completion(chat_completion_kwargs: Dict[str, Any]) -> Union[str, Dict[str, Any]]:

    validate_chat_input(chat_completion_kwargs)
    client = AsyncOpenAI()

    # 시스템 프롬프트
    openai_system_instruction = OPENAI_SYSTEM_INSTRUCTION
    if chat_completion_kwargs.get("add_instruction"):
        openai_system_instruction += "\n\n[User's instruction]\n" + chat_completion_kwargs.get("add_instruction")
    if chat_completion_kwargs.get("custom_instruction"):
        openai_system_instruction = chat_completion_kwargs.get("custom_instruction")

    messages = [{"role": "system", "content": openai_system_instruction}]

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

    # 이미지 입력
    if chat_completion_kwargs.get("image_input"):
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": chat_completion_kwargs.get("user_message")},
                    {"type": "image_url", "image_url": {"url": chat_completion_kwargs.get("image_input")}},
                ],
            }
        )

    else:
        messages.append({"role": "user", "content": chat_completion_kwargs.get("user_message")})

    # 기본 옵션
    openai_kwargs = {
        "model": chat_completion_kwargs.get("model"),
        "messages": messages,
    }

    # 추론
    if chat_completion_kwargs.get("reasoning"):
        if openai_kwargs["model"] not in {"o3", "o4-mini"}:
            openai_kwargs["model"] = "o4-mini"
        openai_kwargs["reasoning_effort"] = "high"

    # 웹 검색
    if chat_completion_kwargs.get("web_search"):
        openai_kwargs["model"] = "gpt-4o-search-preview"

    # 구조화 출력
    try:
        if chat_completion_kwargs.get("structured_output"):
            response = await client.beta.chat.completions.parse(
                **openai_kwargs, response_format=chat_completion_kwargs.get("structured_output")
            )
            logger.info(f"OpenAI response: {response}")
            if response.choices[0].message.parsed is not None:
                return response.choices[0].message.parsed.model_dump()
            else:
                return json.loads(response.choices[0].message.content)
        else:
            response = await client.chat.completions.create(**openai_kwargs)
            return ChatResponse(content=response.choices[0].message.content, model=chat_completion_kwargs.get("model"))

    except Exception as e:
        logger.error(f"Error occured while calling OpenAI API: {e}")
        raise map_openai_error(e)


BAD_REQUEST_ERRORS = (
    _exceptions.NotFoundError,
    _exceptions.UnprocessableEntityError,
    _exceptions.BadRequestError,
)


def map_openai_error(e):
    """OpenAI API 에러를 ClientError 또는 ServerError로 매핑"""
    error_detail = f"OpenAI API 오류: {str(e)} (상세 로그 확인 필요)"

    if isinstance(e, BAD_REQUEST_ERRORS):
        logger.error(f"OpenAI API 클라이언트 오류: {str(e)}")
        return ClientError(error_detail)
    else:
        logger.error(f"OpenAI API 서버 오류: {str(e)}")
        return ServerError(error_detail)
