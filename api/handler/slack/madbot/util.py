import asyncio
import json
import os
import re
import uuid
from functools import wraps

import boto3
import requests

from api.common.config.setting import get_config
from api.common.error.exception import AuthenticationError, BadRequestError, QuotaError
from api.common.util.logger import setup_logger
from api.common.util.url import from_slack_image_url_to_s3_url

logger = setup_logger(__name__)


class ChatHistoryBuffer:
    """대화 기록 관리를 위한 버퍼 클래스"""

    def __init__(self):
        self.assistant_messages = []

    def add_message(self, message: str):
        """assistant 메시지 추가"""
        if message and message.strip():
            self.assistant_messages.append(message.strip())

    def get_combined_message(self) -> str:
        """모든 메시지를 하나로 결합"""
        return "\n\n".join(self.assistant_messages) if self.assistant_messages else ""

    def clear(self):
        """버퍼 초기화"""
        self.assistant_messages.clear()


def chat_postmessage_with_buffer(
    client, channel: str, thread_ts: str, text: str = None, blocks: list = None, buffer: ChatHistoryBuffer = None
):
    """슬랙 메시지 전송과 동시에 chat history buffer에 추가"""
    if text:
        client.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)
        if buffer:
            buffer.add_message(text)

    if blocks:
        client.chat_postMessage(channel=channel, blocks=blocks, thread_ts=thread_ts)
        if buffer:
            # 블록 내용을 텍스트로 변환하여 추가
            block_text = extract_text_from_blocks(blocks)
            if block_text:
                buffer.add_message(block_text)


def extract_text_from_blocks(blocks: list) -> str:
    """슬랙 블록에서 텍스트 내용 추출"""
    texts = []
    for block in blocks:
        if block.get("type") == "section" and block.get("text"):
            text_content = block["text"].get("text", "")
            if text_content:
                texts.append(text_content)
    return "\n".join(texts)


def ensure_state_key(state: dict, key: str, default_value=None):
    """state 키가 존재하지 않으면 기본값으로 초기화"""
    if key not in state:
        state[key] = default_value or {}
    return state[key]


def set_error_state(state: dict, error_type: str, error_message: str):
    """에러 상태를 설정하는 유틸리티 함수"""
    state["error"] = error_type
    state["error_message"] = error_message


def update_chat_history(state: dict, user_message: str = None, assistant_buffer: ChatHistoryBuffer = None):
    """대화 기록 업데이트"""
    # 최상위 chat_history 초기화
    if "chat_history" not in state or state["chat_history"] is None:
        state["chat_history"] = []

    # 사용자 메시지 추가
    if user_message and user_message.strip():
        state["chat_history"].append({"role": "user", "content": user_message.strip()})

    # assistant 메시지 추가
    if assistant_buffer:
        combined_message = assistant_buffer.get_combined_message()
        if combined_message:
            state["chat_history"].append({"role": "assistant", "content": combined_message})
            assistant_buffer.clear()


def add_user_images_to_image_history(state, user_images: list):
    """
    사용자가 업로드한 이미지들을 image_history에 추가
    """
    for i in user_images:
        state["image_history"].append(
            {
                "tag": f"#이미지{i['image_idx']}",
                "url": i["s3_url"],
                "thread_ts": state.get("thread_ts"),
                "chat_history_idx": len(state.get("chat_history", [])),
            }
        )


def add_bot_images_to_image_history(state, image_generation_result):
    """
    AI 생성 이미지들을 image_history에 추가
    """
    for i in image_generation_result:
        state["image_history"].append(
            {
                "tag": f"#이미지{i.image_idx}",
                "url": i.image_url,
                "thread_ts": state.get("thread_ts"),
                "chat_history_idx": len(state.get("chat_history", [])),
            }
        )


def get_image_url_by_tag(state, tag):
    """이미지 태그로 이미지 URL 검색"""
    image_history = state.get("image_history", [])

    for img in image_history:
        if img["tag"] == tag:
            url = img["url"]
            # ImageResponse 객체인 경우 image_url 속성 추출
            if hasattr(url, "image_url"):
                return url.image_url
            else:
                return url
    return None


def get_s3_file_count(s3_prefix: str) -> int:
    """S3 디렉토리 파일 개수 확인"""
    s3_client = boto3.client("s3")

    try:
        response = s3_client.list_objects_v2(Bucket=get_config().S3_BUCKET, Prefix=s3_prefix)
        existing_file_count = response.get("KeyCount", 0)
        logger.info(f"S3 directory {s3_prefix} has {existing_file_count} files.")
        return existing_file_count
    except Exception as e:
        logger.warning(f"Error occurred while checking existing file count in S3: {e}")
        return 0


def get_thread_image_info(thread_id: str) -> dict:
    """S3 디렉토리에서 이미지 파일들을 가져와서 번호순으로 정렬하여 반환
    Returns:
        dict: {"#이미지1": "url1", "#이미지2": "url2", ...}
    """
    s3_client = boto3.client("s3")
    s3_prefix = os.path.join("generative", "madbot", thread_id, "images")

    try:
        response = s3_client.list_objects_v2(Bucket=get_config().S3_BUCKET, Prefix=s3_prefix)

        if "Contents" not in response:
            return {}

        image_files = []
        for obj in response["Contents"]:
            key = obj["Key"]
            filename = key.split("/")[-1]  # 파일명 추출

            # 파일명이 숫자로 시작하는지 확인
            match = re.match(r"^(\d+)_", filename)
            if match:
                image_number = int(match.group(1))
                image_url = f"https://{get_config().S3_BUCKET}.s3.amazonaws.com/{key}"
                image_files.append((image_number, image_url))

        image_files.sort(key=lambda x: x[0])

        thread_image_urls = {}
        for image_number, image_url in image_files:
            thread_image_urls[f"#이미지{image_number}"] = image_url

        logger.info(f"Found {len(thread_image_urls)} images in S3 directory {s3_prefix}")
        return thread_image_urls

    except Exception as e:
        logger.warning(f"Error occurred while fetching thread image URLs: {e}")
        return {}


def get_user_files(client, channel: str, thread_ts: str, event_ts: str, s3_prefix: str):
    """
    첨부 파일을 s3 업로드 후 s3 url로 변환.
    중복 호출 방지 로직으로 슬랙 이벤트의 files 필드가 완전하지 않을 수 있으므로, conversation history에서 완전한 파일 목록을 가져옴.
    """
    user_files_list = []
    try:
        replies = client.conversations_replies(channel=channel, ts=thread_ts)
        messages = replies.get("messages", [])
        for message in messages:
            if message.get("ts") == event_ts:
                user_files_list = message.get("files", [])
                break
    except Exception as e:
        logger.warning(f"Failed to fetch conversation replies to get files: {e}")
        return None

    if not user_files_list:
        return None

    processed_user_files = {"images": [], "documents": []}
    available_image_file_types = ["png", "jpg", "jpeg", "webp"]
    available_document_file_types = ["pdf"]

    # S3 디렉토리의 기존 이미지 파일 개수 확인
    existing_file_count = get_s3_file_count(s3_prefix=s3_prefix)
    image_idx = existing_file_count + 1

    for file in user_files_list:
        file_name = file.get("name")
        file_type = file_name.split(".")[-1].lower()
        if file_type in available_image_file_types:
            image_uuid = str(uuid.uuid4())
            s3_key = os.path.join(s3_prefix, f"{image_idx}_user_upload_{image_uuid}.png")
            s3_url = from_slack_image_url_to_s3_url(file.get("url_private"), get_config().S3_BUCKET, s3_key)

            processed_user_files["images"].append(
                {"name": file_name, "type": file_type, "s3_url": s3_url, "image_idx": image_idx}
            )

            image_idx += 1
        elif file_type in available_document_file_types:
            # TBD
            processed_user_files["documents"].append(
                {"name": file_name, "type": file_type, "s3_url": file.get("url_private")}
            )

    return processed_user_files


def retry_on_error(max_retries: int = 1, delay: float = 5.0):
    """재시도 데코레이터 - 에러 타입별로 재시도 여부 결정"""

    # 재시도하지 않을 에러 타입들
    NON_RETRYABLE_ERRORS = (
        AuthenticationError,
        BadRequestError,
        QuotaError,
    )

    def decorator(func):
        @wraps(func)
        async def wrapper(self, state):
            last_error = None
            for attempt in range(max_retries + 1):
                try:
                    if "error" in state:
                        del state["error"]
                    result = await func(self, state)
                    if not result.get("error"):
                        return result
                    last_error = result.get("error")
                    if attempt < max_retries:
                        logger.warning(
                            f"Retrying {func.__name__} (attempt {attempt + 2}/{max_retries + 1}): {last_error}"
                        )

                        # 슬랙 재시도 안내 메시지 전송
                        try:
                            client = getattr(self, "client", None)
                            slack_state = state.get("slack_state", {})
                            if client and slack_state.get("channel") and slack_state.get("thread_ts"):
                                retry_msg = f"⚠️ 처리 중 오류가 발생했습니다. 잠시 후 재시도합니다..."
                                buffer = getattr(self, "chat_history_buffer", None)
                                chat_postmessage_with_buffer(
                                    client,
                                    channel=slack_state["channel"],
                                    thread_ts=slack_state["thread_ts"],
                                    text=retry_msg,
                                    buffer=buffer,
                                )
                        except Exception as slack_error:
                            logger.warning(f"Failed to send retry notification to Slack: {slack_error}")

                        await asyncio.sleep(delay * (attempt + 1))

                except Exception as e:
                    if isinstance(e, NON_RETRYABLE_ERRORS):
                        logger.info(f"Non-retryable error in {func.__name__}: {e}")
                        state["error"] = str(e)
                        return state

                    last_error = str(e)
                    if attempt < max_retries:
                        logger.warning(
                            f"Retrying {func.__name__} due to exception (attempt {attempt + 2}/{max_retries + 1}): {e}"
                        )

                        # 슬랙 재시도 안내 메시지 전송
                        try:
                            client = getattr(self, "client", None)
                            if client and state.get("channel") and state.get("thread_ts"):
                                retry_msg = f"⚠️ 처리 중 오류가 발생했습니다. 잠시 후 재시도합니다..."
                                buffer = getattr(self, "chat_history_buffer", None)
                                chat_postmessage_with_buffer(
                                    client,
                                    channel=state["channel"],
                                    thread_ts=state["thread_ts"],
                                    text=retry_msg,
                                    buffer=buffer,
                                )
                        except Exception as slack_error:
                            logger.warning(f"Failed to send retry notification to Slack: {slack_error}")
                        await asyncio.sleep(delay * (attempt + 1))
                    else:
                        state["error"] = last_error
                        return state

            state["error"] = f"Failed after {max_retries + 1} attempts: {last_error}"
            return state

        return wrapper

    return decorator
