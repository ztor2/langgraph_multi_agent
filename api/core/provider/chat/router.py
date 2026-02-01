"""채팅 프로바이더 라우터"""

from typing import Any, Dict, List, Optional, Type, Union

from pydantic import BaseModel

from api.common.config.constant import BASE_ANTHROPIC_MODEL, BASE_GOOGLE_MODEL, BASE_OPENAI_MODEL
from api.common.error.exception import ClientError, ServerError
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)

# 프로바이더 설정 매핑
PROVIDER_CONFIG = {
    "openai": {
        "module": "api.core.provider.chat.openai",
        "function": "openai_chat_completion",
        "default_model": BASE_OPENAI_MODEL,
    },
    "google": {
        "module": "api.core.provider.chat.google",
        "function": "google_chat_completion",
        "default_model": BASE_GOOGLE_MODEL,
    },
    "anthropic": {
        "module": "api.core.provider.chat.anthropic",
        "function": "anthropic_chat_completion",
        "default_model": BASE_ANTHROPIC_MODEL,
    },
}


async def chat_completion(
    user_message: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
    provider: Optional[str] = "openai",
    model: Optional[str] = None,
    structured_output: Optional[Union[Type[BaseModel], Dict[str, Any]]] = None,
    reasoning: bool = False,
    web_search: bool = False,
    image_input: Optional[str] = None,
    add_instruction: Optional[str] = None,
    custom_instruction: Optional[str] = None,
    **kwargs,
) -> Union[str, Dict[str, Any]]:
    """채팅 프로바이더 라우터

    Args:
        user_message: 사용자 메시지
        chat_history: 대화 기록
        provider: 사용할 프로바이더 (openai, google, anthropic)
        model: 사용할 모델
        structured_output: 구조화된 출력 스키마
        reasoning: 추론 모드 활성화
        web_search: 웹 검색 활성화
        image_input: 입력 이미지
        add_instruction: 추가 지시사항
        custom_instruction: 커스텀 지시사항
        **kwargs: 프로바이더별 추가 옵션

    Returns:
        Union[str, Dict[str, Any]]: 채팅 응답
    """
    try:
        logger.info(f"Routing chat completion to provider: {provider}")

        # 프로바이더 설정 가져오기
        config = PROVIDER_CONFIG.get(provider)
        if not config:
            logger.error(f"Unsupported API provider: {provider}")
            raise ClientError(f"지원하지 않는 API 프로바이더입니다: {provider}")

        # 동적으로 프로바이더 모듈 import
        import importlib

        module = importlib.import_module(config["module"])
        completion_function = getattr(module, config["function"])

        # 모델이 지정되지 않은 경우 기본 모델 사용
        if model is None:
            model = config["default_model"]

        # 프로바이더별 채팅 완성 함수 호출
        chat_completion_kwargs = {
            "model": model,
            "user_message": user_message,
            "chat_history": chat_history,
            "structured_output": structured_output,
            "reasoning": reasoning,
            "web_search": web_search,
            "image_input": image_input,
            "add_instruction": add_instruction,
            "custom_instruction": custom_instruction,
            **kwargs,
        }

        response = await completion_function(chat_completion_kwargs)

        logger.info(f"Chat completion completed with provider: {provider}, model: {model}")
        return response

    except ClientError:
        # 클라이언트 오류는 그대로 재발생
        raise
    except Exception as e:
        logger.error(f"Unexpected error in chat provider routing: {str(e)}", exc_info=True)
        raise ServerError("채팅 프로바이더 라우팅 중 서버 오류가 발생했습니다")
