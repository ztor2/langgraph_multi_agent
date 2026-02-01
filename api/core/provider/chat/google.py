import json
from typing import Any, Dict

import requests
from google import genai
from google.genai import errors, types
from google.oauth2.service_account import Credentials

from api.common.config.constant import GOOGLE_SYSTEM_INSTRUCTION
from api.common.config.setting import get_google_auth_key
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
async def google_chat_completion(chat_completion_kwargs: Dict[str, Any]):

    validate_chat_input(chat_completion_kwargs)
    google_auth_key = get_google_auth_key()
    credentials = Credentials.from_service_account_info(
        google_auth_key, scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    client = genai.Client(
        vertexai=True,
        credentials=credentials,
        project=google_auth_key["project_id"],
        location="global",
        http_options=types.HttpOptions(api_version="v1"),
    )

    # 시스템 프롬프트
    google_system_instruction = GOOGLE_SYSTEM_INSTRUCTION
    if chat_completion_kwargs.get("add_instruction"):
        google_system_instruction += "\n\n[User's instruction]\n" + chat_completion_kwargs.get("add_instruction")
    if chat_completion_kwargs.get("custom_instruction"):
        google_system_instruction = chat_completion_kwargs.get("custom_instruction")

    # 웹 검색 옵션
    tools = []
    if chat_completion_kwargs.get("web_search"):
        tools.append(types.Tool(google_search=types.GoogleSearch()))

    # 기본 옵션
    generation_content_config = types.GenerateContentConfig(
        tools=tools if len(tools) > 0 else None,
        system_instruction=google_system_instruction,
    )

    # 구조화 출력
    if chat_completion_kwargs.get("structured_output"):
        generation_content_config.response_mime_type = "application/json"
        generation_content_config.response_schema = chat_completion_kwargs.get("structured_output")

    # 추론
    if chat_completion_kwargs.get("reasoning"):
        generation_content_config.thinking_config = types.ThinkingConfig(thinking_budget=1024)

    # 대화 기록
    contents = []
    if chat_completion_kwargs.get("chat_history"):
        chat_history = sorted(chat_completion_kwargs.get("chat_history"), key=lambda x: int(x.get("idx", 0)))
        for chat in chat_history:
            role, content = chat.get("role"), chat.get("content", "")
            if role == "assistant":
                contents.append(types.ModelContent(parts=[types.Part.from_text(text=content)]))
            elif role == "user":
                contents.append(types.UserContent(parts=[types.Part.from_text(text=content)]))

    user_content = [types.Part.from_text(text=chat_completion_kwargs.get("user_message"))]

    # 이미지 입력
    if chat_completion_kwargs.get("image_input"):
        image_input = chat_completion_kwargs.get("image_input")

        if image_input.startswith("data:image/"):
            # base64 데이터 URL 처리 (범용성을 위한 추가 지원)
            import base64

            try:
                media_type, base64_data = image_input.split(",", 1)
                mime_type = media_type.split(":")[1].split(";")[0]
                image_bytes = base64.b64decode(base64_data)
                user_content.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))
            except (ValueError, IndexError) as e:
                logger.warning(f"Invalid base64 image format, falling back to HTTP request: {e}")
                image_bytes = requests.get(image_input).content
                user_content.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
        else:
            # 기존 HTTP/S3 URL 처리 (기본 동작)
            image_bytes = requests.get(image_input).content
            user_content.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))

    contents.append(types.UserContent(parts=user_content))

    try:
        responses = await client.aio.models.generate_content(
            model=chat_completion_kwargs.get("model"), contents=contents, config=generation_content_config
        )
    except Exception as e:
        logger.error(f"Error occurred while calling Google API: {str(e)}")
        raise map_google_error(e)

    logger.info(f"Google API Response: {str(responses)}")

    try:
        if chat_completion_kwargs.get("structured_output"):
            return json.loads(responses.text)
        else:
            return ChatResponse(content=responses.text, model=chat_completion_kwargs.get("model"))
    except Exception as e:
        logger.warning(f"Could not get response from Google API: {str(e)}")
        raise map_google_error(e)


def map_google_error(e):
    """Google API 에러를 ClientError 또는 ServerError로 매핑"""
    error_detail = f"Google API 오류: {str(e)} (상세 로그 확인 필요)"

    if isinstance(e, errors.ClientError):
        logger.error(f"Google API 클라이언트 오류: {str(e)}")
        return ClientError(error_detail)
    else:
        logger.error(f"Google API 서버 오류: {str(e)}")
        return ServerError(error_detail)
