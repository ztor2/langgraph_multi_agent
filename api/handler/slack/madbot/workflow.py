import asyncio
import json
import os
from pathlib import Path
from typing import List

from jinja2 import Environment, FileSystemLoader
from langgraph.graph import END, StateGraph
from slack_sdk import WebClient

from api.common.config.constant import SLACK_FORMAT_INSTRUCTION
from api.common.config.setting import get_config
from api.common.util.logger import log_core, setup_logger
from api.core.provider.chat import chat_completion
from api.core.provider.image import ImageResponse
from api.core.provider.image.flux import flux_multi_image_to_image, flux_resize_image
from api.core.provider.image.pixelcut import pixelcut_remove_background, pixelcut_upscale_image
from api.core.provider.image.router import image_generation
from api.core.provider.image.util import add_temporary_background, detect_transparency
from api.database.client import LangGraphCheckpointerPool
from api.handler.slack.adcopy_review.samsungfire import ReviewerSamsungfire
from api.handler.slack.madbot.schema import (
    ImageTaskClassifierResponse,
    ImageTaskType,
    MadbotState,
    TaskClassifierResponse,
    TaskType,
)
from api.handler.slack.madbot.util import (
    ChatHistoryBuffer,
    add_bot_images_to_image_history,
    add_user_images_to_image_history,
    chat_postmessage_with_buffer,
    get_image_url_by_tag,
    retry_on_error,
    set_error_state,
    update_chat_history,
)

logger = setup_logger(__name__)

# Jinja2 템플릿 환경 설정
TEMPLATE_DIR = Path(__file__).parent / "templates"
jinja_env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), trim_blocks=True, lstrip_blocks=True)


# 워크플로우 정의
class MadbotWorkflow:
    def __init__(self, client: WebClient):
        self.client = client
        self.workflow = StateGraph(MadbotState)
        self.chat_history_buffer: ChatHistoryBuffer = ChatHistoryBuffer()  # 현재 대화의 임시 버퍼
        self._setup_graph()

    def _setup_graph(self):
        """워크플로우 그래프 설정"""

        #### <노드 설정> ####

        # 대화 준비 노드 (입력 검증, 사용자 메시지 추가, 버퍼 초기화, 파일 안내, 대화 요약)
        self.workflow.add_node("prepare_chat", self.prepare_chat_node)

        # 작업 분류 노드
        self.workflow.add_node("classify_task", self.classify_task_node)
        self.workflow.add_node("classify_image_task", self.route_image_task_node)

        # 이미지 작업 노드
        self.workflow.add_node("text_to_image", self.text_to_image_node)
        self.workflow.add_node("image_to_image", self.image_to_image_node)
        self.workflow.add_node("multi_image_to_image", self.multi_image_to_image_node)
        self.workflow.add_node("image_remove_background", self.image_remove_background_node)
        self.workflow.add_node("image_resize", self.image_resize_node)
        self.workflow.add_node("image_upscale", self.image_upscale_node)

        # 심의 작업 노드
        self.workflow.add_node("pdf_conversion", self.pdf_conversion_node)
        self.workflow.add_node("samsungfire_reviewer", self.samsungfire_reviewer_node)

        # 일반 대화 노드
        self.workflow.add_node("general_chat", self.general_chat_node)
        self.workflow.add_node("general_search_chat", self.general_search_chat_node)

        # 에러 핸들러 노드
        self.workflow.add_node("error_handler", self.error_handler_node)

        # 결과 전송 노드
        self.workflow.add_node("send_result", self.send_result_node)
        # 채팅 기록 최종 처리 노드
        self.workflow.add_node("update_chat_history", self.update_chat_history_node)

        #### <워크플로우 진입점 설정> ####
        self.workflow.set_entry_point("prepare_chat")

        #### <엣지 설정> ####

        # 대화 준비 노드
        self.workflow.add_edge("prepare_chat", "classify_task")

        # 1차 작업 분류
        self.workflow.add_conditional_edges(
            "classify_task",
            self.route_by_task_type,
            {
                TaskType.GENERAL_CHAT: "general_chat",
                TaskType.GENERAL_SEARCH_CHAT: "general_search_chat",
                TaskType.IMAGE_TASK: "classify_image_task",
                TaskType.PDF_CONVERSION: "pdf_conversion",
                TaskType.SAMSUNGFIRE_REVIEWER: "samsungfire_reviewer",
                TaskType.UNKNOWN: "error_handler",
            },
        )
        # 이미지 작업 라우팅
        self.workflow.add_conditional_edges(
            "classify_image_task",
            self.route_image_task_type,
            {
                "error": "error_handler",
                ImageTaskType.TEXT_TO_IMAGE: "text_to_image",
                ImageTaskType.IMAGE_TO_IMAGE: "image_to_image",
                ImageTaskType.MULTI_IMAGE_TO_IMAGE: "multi_image_to_image",
                ImageTaskType.IMAGE_REMOVE_BACKGROUND: "image_remove_background",
                ImageTaskType.IMAGE_RESIZE: "image_resize",
                ImageTaskType.IMAGE_UPSCALE: "image_upscale",
            },
        )

        # 이미지 작업 후 이미지 사이즈 조정 및 에러 판단 로직
        for node in [
            "text_to_image",
            "image_to_image",
            "multi_image_to_image",
            "image_remove_background",
            "image_upscale",
        ]:
            self.workflow.add_conditional_edges(
                node,
                self.check_resize_and_error,
                {"error": "error_handler", "resize": "image_resize", "continue": "send_result"},
            )

        # 기능 노드와 에러 노드 연결
        for node in [
            "samsungfire_reviewer",
            "general_chat",
            "general_search_chat",
            "pdf_conversion",
            "image_resize",
        ]:
            self.workflow.add_conditional_edges(
                node, self.check_error_occurred, {"error": "error_handler", "continue": "send_result"}
            )
        # 에러 핸들러 노드와 결과 전송 노드 연결
        self.workflow.add_edge("error_handler", "send_result")

        # 결과 전송 후 chat_history 업데이트
        self.workflow.add_edge("send_result", "update_chat_history")

        # 워크플로우 종료
        self.workflow.add_edge("update_chat_history", END)

    def route_by_task_type(self, state: MadbotState) -> str:
        if state.get("error"):
            return TaskType.UNKNOWN
        task_type = state.get("task_type")
        if not task_type:
            logger.error("task_type is None, routing to error_handler")
            return TaskType.UNKNOWN
        return task_type

    def route_image_task_type(self, state: MadbotState) -> str:
        if state.get("error"):
            return "error"
        image_task_type = state.get("image_task_type")
        if not image_task_type:
            logger.error("image_task_type is None, routing to error_handler")
            set_error_state(state, "missing_image_task_type", "이미지 작업 유형을 분류할 수 없습니다.")
            return "error"
        return image_task_type

    def check_resize_and_error(self, state: MadbotState) -> str:
        """이미지 사이즈 조정 필요 여부 및 에러 발생 여부 체크"""
        if state.get("error"):
            return "error"
        if state.get("width") and state.get("height") and state.get("image_task_type") != ImageTaskType.IMAGE_RESIZE:
            return "resize"
        return "continue"

    def check_error_occurred(self, state: MadbotState) -> str:
        """에러 발생 여부 체크"""
        if state.get("error"):
            return "error"
        return "continue"

    def get_mermaid_diagram(self) -> str:
        """워크플로우의 시각화"""
        app = self.workflow.compile()
        return app.get_graph().draw_mermaid()

    async def prepare_chat_node(self, state: MadbotState) -> MadbotState:
        """대화 준비: 입력 검증, 사용자 메시지 추가, 버퍼 초기화, 파일 안내, 대화 요약"""
        logger.info("Entering node - prepare_chat_node")

        # 사용자 입력 검증
        user_message = state.get("user_message")
        if not user_message or not user_message.strip():
            logger.warning("사용자 메시지가 없거나 비어있습니다.")
            set_error_state(state, "user_input_validation_error", "입력이 확인되지 않습니다. 다시 시도해주세요.")
            return state

        # 슬랙봇 멘션 제거
        slack_bot_user_id = get_config().SLACK_BOT_USER_ID
        mention_pattern = f"<@{slack_bot_user_id}>"
        if mention_pattern in user_message:
            user_message_cleaned = user_message.replace(mention_pattern, "").strip()
            logger.info(f"슬랙봇 멘션 제거: '{mention_pattern}' 제거됨")
            # state에 정제된 메시지 업데이트
            state["user_message"] = user_message_cleaned
            user_message = user_message_cleaned

        # 사용자 메시지를 chat_history에 추가
        update_chat_history(state, user_message=user_message)

        # chat_history_buffer 초기화
        self.chat_history_buffer = ChatHistoryBuffer()

        # 파일 업로드 안내 메시지 처리
        user_files = state.get("user_files")
        if user_files and user_files.get("images"):
            buffer = self.chat_history_buffer

            blocks = []
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "업로드가 완료되었습니다. 이미지를 재참조하려면 이미지 태그를 사용해주세요.\n",
                    },
                }
            )
            for image in user_files["images"]:
                image_tag = image["image_idx"]
                blocks.append(
                    {
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": f"이미지 태그: *#\u200b이미지{image_tag}*"},
                        "accessory": {"type": "image", "image_url": image["s3_url"], "alt_text": f"이미지{image_tag}"},
                    }
                )
                blocks.append({"type": "divider"})

            chat_postmessage_with_buffer(
                self.client,
                channel=state.get("channel"),
                thread_ts=state.get("thread_ts"),
                blocks=blocks,
                buffer=buffer,
            )

        chat_history = state.get("chat_history")
        if not chat_history or len(chat_history) < 2:
            state["chat_history_summary"] = None
            return state

        if not state.get("is_retry", False):
            buffer = self.chat_history_buffer
            chat_postmessage_with_buffer(
                self.client,
                channel=state.get("channel"),
                thread_ts=state.get("thread_ts"),
                text=":madup_face2: 요청을 분석 중입니다...\n",
                buffer=buffer,
            )

        # 대화 기록 문자열 생성 (마지막 메시지 제외한 이전 대화)
        previous_messages = chat_history[:-1] if len(chat_history) > 1 else []
        current_user_message = chat_history[-1]["content"] if chat_history else user_message

        previous_history_str = "\n".join([f"{i['role']}: {i['content']}" for i in previous_messages])

        # Jinja2 템플릿 렌더링
        template = jinja_env.get_template("chat_history_summary.j2")
        chat_history_summary_prompt = template.render(
            previous_history_str=previous_history_str, current_user_message=current_user_message
        )

        try:
            chat_history_summary_response = await chat_completion(
                user_message=chat_history_summary_prompt, provider="openai", model="gpt-5-nano"
            )
            state["chat_history_summary"] = chat_history_summary_response.content
            logger.info(f"Chat history summary: {state['chat_history_summary']}")
        except Exception as e:
            logger.error(f"Error summarizing chat history: {e}")
            state["chat_history_summary"] = None
            set_error_state(state, "chat_history_summary_error", "요청 분석 중 오류가 발생했습니다.")

        return state

    async def classify_task_node(self, state: MadbotState) -> MadbotState:
        """1차 작업 분류"""
        logger.info(f"노드 진입 - classify_task node")
        user_message = state.get("user_message")
        is_retry = state.get("is_retry", False)

        # 재시도 시 안내 메시지 전송 및 컨텍스트 추가
        retry_context = None
        if is_retry:
            buffer = self.chat_history_buffer
            chat_postmessage_with_buffer(
                self.client,
                channel=state.get("channel"),
                thread_ts=state.get("thread_ts"),
                text=":hourglass: 재시도 중입니다...\n",
                buffer=buffer,
            )

            retry_context = """
⚠️ 재시도 요청: 이전에 'general_chat'으로 분류되었지만 사용자가 재시도를 요청했다.
사용자가 실제로는 이미지 생성, PDF 변환, 웹 검색 등 다른 작업을 원할 가능성이 높으니 더 신중하게 분류하자.
"""

        chat_history_summary = state.get("chat_history_summary")

        # Jinja2 템플릿 렌더링
        template = jinja_env.get_template("task_classification.j2")
        classify_prompt = template.render(
            user_message=user_message, chat_history_summary=chat_history_summary, retry_context=retry_context
        )
        try:
            result = await chat_completion(
                user_message=classify_prompt,
                structured_output=TaskClassifierResponse,
                # provider="google",
                # model="gemini-3-pro-preview",
                provider="openai",
                model="gpt-5.2",
            )

            if result["type"] == "unknown":
                set_error_state(state, "unknown_task_type", "알 수 없는 작업 요청입니다.")
                state["error_node"] = "classify_task_node"
                logger.error("classify_task_node error: unknown_task_type")
                return state

        except Exception as e:
            set_error_state(state, "classify_task_node_error", "작업 분류 중 오류가 발생했습니다.")
            state["error_node"] = "classify_task_node"
            logger.error(f"classify_task_node error: {e}", exc_info=True)
            return state

        state["task_type"] = TaskType(result["type"])

        log_channel = state.get("log_channel")
        log_thread_ts = state.get("log_thread_ts")
        task_type = str(result.get("type")).split(".")[-1]
        if log_channel and log_thread_ts:
            self.client.chat_postMessage(
                channel=log_channel, thread_ts=log_thread_ts, text=f"워크플로우 시작 - 작업 유형: {task_type.upper()}"
            )

        return state

    async def route_image_task_node(self, state: MadbotState) -> MadbotState:
        """2차 이미지 작업 분류"""
        logger.info(f"Entering node - route_image_task node")
        channel = state.get("channel")
        thread_ts = state.get("thread_ts")
        chat_history_summary = state.get("chat_history_summary")
        user_message = state.get("user_message")

        # 1. 사용자가 업로드한 이미지가 있는지 확인하고 target_image_urls 설정
        user_files = state.get("user_files")
        if user_files and user_files.get("images"):
            add_user_images_to_image_history(state, user_files["images"])

            target_image_urls = [img["s3_url"] for img in user_files["images"]]
            state["target_image_urls"] = target_image_urls
            logger.info(f"업로드된 이미지 갯수: {len(target_image_urls)}")

        image_history = state.get("image_history", [])
        image_tag_list = [img.get("tag") for img in image_history]
        image_tag_list_prompt = "\n".join(image_tag_list)

        chat_history_summary = state.get("chat_history_summary")

        # Jinja2 템플릿 렌더링
        template = jinja_env.get_template("image_task_classification.j2")
        image_classify_prompt = template.render(
            user_message=user_message,
            chat_history_summary=chat_history_summary,
            image_tag_list_prompt=image_tag_list_prompt,
        )

        result = await chat_completion(
            user_message=image_classify_prompt,
            structured_output=ImageTaskClassifierResponse,
            # provider="google",
            # model="gemini-3-pro-preview",
            provider="openai",
            model="gpt-5.2",
        )

        state["image_task_type"] = ImageTaskType(result["image_task_type"])
        state["width"] = result.get("width")
        state["height"] = result.get("height")
        state["num_samples"] = result.get("num_samples")
        state["provider"] = result.get("provider", "google")  # 프로바이더 설정, 기본값 google

        # 업스케일 옵션 설정 - image_upscale 작업일 때만 적용, 기본값 2
        if state["image_task_type"] == ImageTaskType.IMAGE_UPSCALE:
            state["upscale_option"] = result.get("upscale_option") or 2
        else:
            state["upscale_option"] = None

        # 최대 3장의 이미지만 생성할 수 있음
        if state.get("num_samples") and state["num_samples"] > 3:
            set_error_state(state, "max_images_exceeded", "한 번에 최대 3개의 이미지만 생성할 수 있습니다.")
            return state

        # 3. 이미지 URL 설정 로직 개선
        # 3-1. 업로드된 이미지가 없고, 스레드 이미지 태그가 있는 경우
        if not state.get("target_image_urls") and result.get("target_image_tags"):
            target_image_urls = []
            for target_image in result["target_image_tags"]:
                image_url = get_image_url_by_tag(state, target_image)
                if image_url:
                    target_image_urls.append(image_url)
                    logger.info(f"타겟 이미지 정보: {target_image}: {image_url}")
                else:
                    logger.warning(f"이미지 정보를 찾을 수 없습니다.")

            if target_image_urls:
                state["target_image_urls"] = target_image_urls
                state["target_image_tags"] = result["target_image_tags"]
                logger.info(f"태그에서 target_image_urls 설정: {target_image_urls}")
            else:
                set_error_state(
                    state, "image_not_found", "요청한 이미지를 찾을 수 없습니다. 이미지 태그를 확인해주세요."
                )
                return state
        elif not state.get("target_image_urls"):
            # 업로드된 이미지도 없고 스레드 이미지 태그도 없는 경우
            state["target_image_tags"] = None
            logger.info("타겟 이미지를 찾을 수 없습니다.")

        # 4. 이미지가 필요한 작업인데 이미지가 없는 경우 에러
        if state.get("image_task_type") != "text_to_image" and not state.get("target_image_urls"):
            set_error_state(
                state,
                "image_required",
                "이 작업은 이미지가 필요합니다. 이미지를 업로드하거나 이미지 태그를 사용해주세요.",
            )
            logger.error(f"이미지 작업 요청이지만 이미지가 없습니다. {state.get('image_task_type')}")
            return state

        image_task_type_map_kr = {
            ImageTaskType.TEXT_TO_IMAGE: "텍스트 → 이미지 생성",
            ImageTaskType.IMAGE_TO_IMAGE: "이미지 수정",
            ImageTaskType.MULTI_IMAGE_TO_IMAGE: "복수 이미지 참조 생성",
            ImageTaskType.IMAGE_REMOVE_BACKGROUND: "배경 제거",
            ImageTaskType.IMAGE_RESIZE: "리사이징",
            ImageTaskType.IMAGE_UPSCALE: "업스케일링",
        }
        info_message = ""
        target_image_tags = state.get("target_image_tags")
        if target_image_tags:
            target_image_tags_txt = ", ".join(target_image_tags)
            info_message = f"{target_image_tags_txt}에 "
        image_task_type = image_task_type_map_kr[state.get("image_task_type")]
        if state.get("image_task_type") != ImageTaskType.IMAGE_RESIZE and state.get("width") and state.get("height"):
            image_task_type += " + 리사이즈"
        info_message += f"{image_task_type} 작업을 시작합니다. 잠시만 기다려주세요.\n"
        if channel and thread_ts:
            buffer = self.chat_history_buffer
            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, text=info_message, buffer=buffer
            )

        return state

    # 노드 설정
    @retry_on_error(max_retries=1, delay=5.0)
    async def text_to_image_node(self, state: MadbotState) -> MadbotState:
        """이미지 생성"""
        logger.info(f"노드 진입 - text_to_image_node")
        try:
            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id", ""), "images")
            provider = state.get("provider", "google")
            chat_context = state.get("chat_history_summary")  # 대화 요약 가져오기
            logger.info(f"Using provider: {provider} for text-to-image generation")

            generation_results = await image_generation(
                prompt=state.get("user_message", ""),
                provider=provider,
                s3_prefix=s3_prefix,
                num_samples=state.get("num_samples") or 1,
                chat_context=chat_context,  # 대화 컨텍스트 전달
            )

            # state에는 딕셔너리로 저장
            state["result_images"] = [img.model_dump() for img in generation_results]
            # image_history에는 ImageResponse로 전달
            add_bot_images_to_image_history(state, generation_results)
            logger.info(f"text_to_image 완료: {len(generation_results)}개 이미지 생성")
        except Exception as e:
            set_error_state(state, "text_to_image_node_error", "텍스트 → 이미지 생성 작업 중 오류가 발생했습니다.")
            logger.error(f"text_to_image_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def image_to_image_node(self, state: MadbotState) -> MadbotState:
        """이미지 수정"""
        logger.info(f"노드 진입 - image_to_image_node")
        if not state.get("target_image_urls"):
            set_error_state(state, "image_required", "이미지가 제공되지 않았습니다.")
            return state
        try:

            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id", ""), "images")
            tmp_s3_prefix = os.path.join("generative", "madbot", state.get("thread_id", ""), "tmp")
            provider = state.get("provider", "google")
            chat_context = state.get("chat_history_summary")  # 대화 요약 가져오기
            logger.info(f"Using provider: {provider} for image-to-image generation")

            generation_results = []

            for target_image_url in state.get("target_image_urls", []):
                # 투명도 탐지
                has_transparency = await detect_transparency(target_image_url)

                if has_transparency:
                    # 투명 PNG 프로세스
                    logger.info(f"투명 PNG 감지 - 임시 배경 기반 이미지 수정 (provider: {provider})")

                    # 임시 배경 추가
                    logger.info("임시 배경 추가 중...")
                    temp_bg_url = await add_temporary_background(
                        image_url=target_image_url, s3_prefix=tmp_s3_prefix, background_type="gray"
                    )

                    modified_responses = await image_generation(
                        prompt=state.get("user_message", ""),
                        ref_image_url=temp_bg_url,
                        provider=provider,
                        s3_prefix=s3_prefix,
                        aspect_ratio=None,
                        num_samples=state.get("num_samples") or 1,
                        chat_context=chat_context,
                    )

                    # 배경 제거
                    logger.info("임시 배경 제거 중...")
                    for modified_img in modified_responses:
                        try:
                            final_results = pixelcut_remove_background(
                                image_url=modified_img.image_url, s3_prefix=s3_prefix, num_samples=1
                            )

                            # 배경 제거 결과를 generation_results에 추가
                            for final_result in final_results:
                                generation_results.append(
                                    ImageResponse(
                                        image_url=final_result.image_url,
                                        image_idx=modified_img.image_idx,
                                        model=f"{provider}+pixelcut",
                                        prompt=state.get("user_message", ""),
                                    )
                                )

                            logger.info(f"투명 PNG 이미지 수정 완료 (idx: {modified_img.image_idx})")

                        except Exception as e:
                            logger.error(f"이미지 수정 후 배경 제거 실패: {e}", exc_info=True)
                            # 배경 제거 실패 시 수정된 이미지라도 반환
                            generation_results.append(
                                ImageResponse(
                                    image_url=modified_img.image_url,
                                    image_idx=modified_img.image_idx,
                                    model=provider,
                                    prompt=state.get("user_message", ""),
                                )
                            )

                else:
                    logger.info(f"일반 이미지 - 표준 이미지 수정")
                    result_responses = await image_generation(
                        prompt=state.get("user_message", ""),
                        ref_image_url=target_image_url,
                        provider=provider,
                        s3_prefix=s3_prefix,
                        aspect_ratio=None,
                        num_samples=state.get("num_samples") or 1,
                        chat_context=chat_context,
                    )

                    generation_results.extend(result_responses)

            # state에는 딕셔너리로 저장
            state["result_images"] = [img.model_dump() for img in generation_results]
            # image_history에는 ImageResponse로 전달
            add_bot_images_to_image_history(state, generation_results)
            logger.info(f"image_to_image 완료: {len(generation_results)}개 이미지 생성")
        except Exception as e:
            set_error_state(state, "image_to_image_node_error", "이미지 수정 작업 중 오류가 발생했습니다.")
            logger.error(f"image_to_image_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def image_remove_background_node(self, state: MadbotState) -> MadbotState:
        """배경 제거"""
        logger.info(f"노드 진입 - image_remove_background_node")
        if not state.get("target_image_urls"):
            set_error_state(state, "image_required", "이미지가 제공되지 않았습니다.")
            return state
        try:
            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id"), "images")
            result_images = []
            for image_url in state.get("target_image_urls", []):
                results = pixelcut_remove_background(
                    image_url=image_url, s3_prefix=s3_prefix, num_samples=state.get("num_samples") or 1
                )
                result_images.extend(results)
            state["result_images"] = [img.model_dump() for img in result_images]
            add_bot_images_to_image_history(state, result_images)
            logger.info(f"image_remove_background 완료: {len(result_images)}개 이미지 생성")
        except Exception as e:
            set_error_state(state, "image_remove_background_node_error", "배경 제거 작업 중 오류가 발생했습니다.")
            logger.error(f"image_remove_background_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def image_upscale_node(self, state: MadbotState) -> MadbotState:
        """이미지 확대"""
        logger.info(f"노드 진입 - image_upscale_node")

        if state.get("result_images"):
            input_images = [i["image_url"] for i in state.get("result_images")]
        elif state.get("target_image_urls"):
            input_images = state.get("target_image_urls")
        else:
            set_error_state(state, "image_required", "이미지가 제공되지 않았습니다.")
            return state
        try:
            result_images = []
            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id"), "images")
            upscale_scale = state.get("upscale_option") or 2  # 기본값 2
            for image_url in input_images:
                results = pixelcut_upscale_image(
                    image_url, s3_prefix=s3_prefix, num_samples=state.get("num_samples") or 1, scale=upscale_scale
                )
                result_images.extend(results)
            state["result_images"] = [img.model_dump() for img in result_images]
            add_bot_images_to_image_history(state, result_images)
            logger.info(f"image_upscale 완료: {len(result_images)}개 이미지 생성 (배율: x{upscale_scale})")
        except Exception as e:
            set_error_state(state, "image_upscale_node_error", "이미지 업스케일 작업 중 오류가 발생했습니다.")
            logger.error(f"image_upscale_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def image_resize_node(self, state: MadbotState) -> MadbotState:
        """이미지 리사이징"""
        logger.info(f"노드 진입 - image_resize_node")

        if state.get("result_images"):
            input_images = [i["image_url"] for i in state.get("result_images")]
        elif state.get("target_image_urls"):
            input_images = state.get("target_image_urls")
        else:
            set_error_state(state, "image_required", "이미지가 제공되지 않았습니다.")
            return state
        if not (state.get("width") and state.get("height")):
            set_error_state(state, "image_size_required", "이미지 크기 정보가 제공되지 않았습니다.")
            return state
        try:
            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id"), "images")
            tmp_s3_prefix = os.path.join("generative", "madbot", state.get("thread_id"), "tmp")
            result_image_objects = []

            for image_url in input_images:
                result_items = await flux_resize_image(
                    image_url=image_url,
                    target_width=state["width"],
                    target_height=state["height"],
                    s3_prefix=s3_prefix,
                    tmp_s3_prefix=tmp_s3_prefix,
                    num_samples=state.get("num_samples") or 1,
                )

                # ImageResponse 리스트 반환
                result_image_objects.extend(result_items)

            state["result_images"] = [img.model_dump() for img in result_image_objects]
            add_bot_images_to_image_history(state, result_image_objects)
            logger.info(
                f"image_resize 완료: {len(result_image_objects)}개 이미지 생성 "
                f"(크기: {state['width']}x{state['height']})"
            )
        except Exception as e:
            set_error_state(state, "image_resize_node_error", "이미지 리사이징 작업 중 오류가 발생했습니다.")
            logger.error(f"image_resize_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def multi_image_to_image_node(self, state: MadbotState) -> MadbotState:
        """이미지 여러 장을 하나의 이미지로 변환"""
        logger.info(f"노드 진입 - multi_image_to_image_node")
        # multi_image_to_image는 현재 flux만 지원
        if state.get("provider") and state.get("provider") != "flux":
            logger.info(f"multi_image_to_image는 flux 프로바이더만 지원합니다. flux를 사용합니다.")

        if not state.get("target_image_urls"):
            set_error_state(state, "image_required", "이미지가 제공되지 않았습니다.")
            return state
        if len(state["target_image_urls"]) != 2:
            set_error_state(state, "image_count_error", "복수 이미지 참조 생성은 정확히 2개의 이미지가 필요합니다.")
            return state
        try:
            s3_prefix = os.path.join("generative", "madbot", state.get("thread_id"), "images")
            results = await flux_multi_image_to_image(
                request=state.get("user_message"),
                s3_prefix=s3_prefix,
                image_urls=state["target_image_urls"],
                num_samples=state.get("num_samples") or 1,
            )
            state["result_images"] = [img.model_dump() for img in results]
            add_bot_images_to_image_history(state, results)
            logger.info(f"multi_image_to_image 완료: {len(results)}개 이미지 생성")
        except Exception as e:
            set_error_state(
                state, "multi_image_to_image_node_error", "복수 이미지 참조 생성 작업 중 오류가 발생했습니다."
            )
            logger.error(f"multi_image_to_image_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def pdf_conversion_node(self, state: MadbotState) -> MadbotState:
        """PDF 파일 변환"""
        logger.info(f"노드 진입 - pdf_conversion_node")
        try:
            # PDF 변환 버튼이 포함된 메시지 전송
            channel = state.get("channel")
            thread_ts = state.get("thread_ts")
            blocks = [
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {"type": "plain_text", "text": "PDF 변환 시작", "emoji": True},
                            "action_id": "start_pdf_conversion",
                            "value": json.dumps(
                                {"action": "open_pdf_conversion_modal", "channel_id": channel, "thread_ts": thread_ts}
                            ),
                        }
                    ],
                },
            ]
            state["result_message"] = (
                "📄 PDF 파일을 텍스트로 변환해드릴까요?\n내용을 추출해서 구글 스프레드시트에 깔끔하게 정리해드려요!\n아래 버튼을 눌러 바로 시작해보세요 :)"
            )
            state["blocks"] = blocks
        except Exception as e:
            set_error_state(state, "pdf_conversion_node_error", "PDF 파일 변환 작업 중 오류가 발생했습니다.")
            logger.error(f"pdf_conversion_node 오류 발생: {e}")
        return state

    async def samsungfire_reviewer_node(self, state: MadbotState) -> MadbotState:
        """삼성화재 심의"""
        logger.info(f"노드 진입 - samsungfire_reviewer_node")
        try:
            reviewer_samsungfire = ReviewerSamsungfire()
            reviewer_samsungfire_result = await reviewer_samsungfire.review_copy(
                slack_client=self.client,
                channel=state.get("channel"),
                thread_ts=state.get("thread_ts"),
                reviewer_name="samsung_fire",
            )
            state["result_message"] = reviewer_samsungfire_result
        except Exception as e:
            set_error_state(state, "samsungfire_reviewer_node_error", "삼성화재 심의 작업 중 오류가 발생했습니다.")
            logger.error(f"samsungfire_reviewer_node 오류 발생: {e}")
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def general_chat_node(self, state: MadbotState) -> MadbotState:
        """일반 대화 노드"""
        logger.info(f"노드 진입 - general_chat_node")

        chat_history_summary = state.get("chat_history_summary", None)
        user_message = state.get("user_message", "")
        target_image_urls = state.get("target_image_urls")
        image_input = target_image_urls[0] if target_image_urls else None
        add_instruction = SLACK_FORMAT_INSTRUCTION
        if chat_history_summary:
            add_instruction += f"\n만약 스레드의 대화 기록이 필요하다면, 다음 대화 기록 요약 내용을 참고해. \n<스레드 대화 기록 요약>\n{chat_history_summary}"

        response = await chat_completion(
            user_message=user_message,
            add_instruction=add_instruction,
            # chat_history=chat_history_summary,
            image_input=image_input,
            # provider="google",
            # model="gemini-3-pro-preview",
            provider="openai",
            model="gpt-5.2",
        )

        state["result_message"] = response.content
        retry_blocks = [
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": ":4삼각형오른쪽: 재시도", "emoji": True},
                        "action_id": "retry_workflow",
                        "value": json.dumps(
                            {
                                "action": "retry_workflow",
                                "channel": state.get("channel"),
                                "thread_ts": state.get("thread_ts"),
                                "ts": state.get("ts"),
                                "client_msg_id": state.get("client_msg_id"),
                                "user_message": user_message,
                            }
                        ),
                    }
                ],
            },
            {"type": "divider"},
        ]
        state["blocks"] = retry_blocks
        return state

    @retry_on_error(max_retries=1, delay=5.0)
    async def general_search_chat_node(self, state: MadbotState) -> MadbotState:
        """검색 기반 대화 노드"""
        logger.info(f"노드 진입 - general_search_chat_node")

        chat_history_summary = state.get("chat_history_summary", None)
        user_message = state.get("user_message", "")

        add_instruction = SLACK_FORMAT_INSTRUCTION
        if chat_history_summary:
            add_instruction += f"\n사용자의 마지막 메시지에 집중하되, 정보가 부족할 시 답변에 다음 이전 대화 기록 요약을 참고해. \n\n<스레드 대화 기록 요약>\n{chat_history_summary}"

        response = await chat_completion(
            provider="google",
            model="gemini-3-pro-preview",
            # provider="openai",
            # model="gpt-5.2",
            user_message=user_message,
            add_instruction=add_instruction,
            # chat_history=chat_history,
            web_search=True,
        )

        state["result_message"] = response.content
        return state

    async def update_chat_history_node(self, state: MadbotState) -> MadbotState:
        """대화 기록 최종 처리"""
        logger.info(f"노드 진입 - update_chat_history")

        buffer = self.chat_history_buffer

        # 버퍼의 모든 메시지를 chat_history에 추가
        if buffer:
            update_chat_history(state, assistant_buffer=buffer)

        return state

    async def send_result_node(self, state: MadbotState) -> MadbotState:
        """결과 전송 노드"""
        logger.info(f"노드 진입 - send_result")

        channel = state.get("channel")
        thread_ts = state.get("thread_ts")
        log_channel = state.get("log_channel")
        log_thread_ts = state.get("log_thread_ts")
        buffer = self.chat_history_buffer

        # 1. 에러 처리
        if state.get("error_message"):
            error_message = state.get("error_message")
            error_type = state.get("error", "unknown_error")
            error_node = state.get("error_node", "unknown_node")

            log_error_message = f"워크플로우 오류 발생: {error_type.upper()}"
            user_error_message = f"요청 처리 중 오류가 발생했습니다:\n{error_message}"

            if log_channel and log_thread_ts:
                self.client.chat_postMessage(channel=log_channel, text=log_error_message, thread_ts=log_thread_ts)

            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, text=user_error_message, buffer=buffer
            )

        # 2. 이미지 결과
        elif state.get("result_images"):
            # 모델명 매핑

            result_detail = []

            # 생성, 수정 작업 시 모델명 표시
            if state.get("image_task_type") in [
                ImageTaskType.TEXT_TO_IMAGE,
                ImageTaskType.IMAGE_TO_IMAGE,
                ImageTaskType.MULTI_IMAGE_TO_IMAGE,
            ]:
                provider = state.get("provider", "google")
                provider_name_map = {"flux": "Flux", "google": "Gemini", "openai": "GPT"}
                provider_display_name = provider_name_map.get(provider, provider.capitalize())

                result_detail.append(f"사용된 모델: {provider_display_name}")

            # 업스케일 작업일 경우 배율 표시
            if state.get("image_task_type") == ImageTaskType.IMAGE_UPSCALE and state.get("upscale_option"):
                result_detail.append(f"업스케일 배율: x{state['upscale_option']}")

            # 리사이즈 작업일 경우 이미지 크기 표시
            if (
                state.get("image_task_type") == ImageTaskType.IMAGE_RESIZE
                and state.get("width")
                and state.get("height")
            ):
                result_detail.append(f"크기: {state['width']}x{state['height']}")

            result_message = "이미지 생성이 완료되었습니다."

            if result_detail:
                result_message += f" ({', '.join(result_detail)})"

            blocks = [
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": result_message},
                },
                {"type": "divider"},
            ]

            image_result_text = "이미지 태그: "
            for idx, result_image in enumerate(state["result_images"]):
                image_url = result_image["image_url"]
                image_idx = result_image["image_idx"]
                image_result_text += f"<{image_url}|#이미지{image_idx}>"
                if idx < len(state["result_images"]) - 1:
                    image_result_text += " | "
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": image_result_text}})

            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, blocks=blocks, buffer=buffer
            )

        # 3. 텍스트 메시지(+ 블록) 결과
        elif state.get("result_message"):
            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, text=state["result_message"], buffer=buffer
            )

            if state.get("blocks"):
                chat_postmessage_with_buffer(
                    self.client, channel=channel, thread_ts=thread_ts, blocks=state["blocks"], buffer=buffer
                )

        # 4. 블록만 있는 경우
        elif state.get("blocks"):
            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, blocks=state["blocks"], buffer=buffer
            )

        # 5. 결과가 없는 경우
        else:
            fallback_message = "출력할 정보가 없습니다. 다시 시도해주세요."
            chat_postmessage_with_buffer(
                self.client, channel=channel, thread_ts=thread_ts, text=fallback_message, buffer=buffer
            )

        return state

    async def error_handler_node(self, state: MadbotState) -> MadbotState:
        """에러 처리 노드"""
        logger.info(f"노드 진입 - error_handler_node")

        channel = state.get("channel")
        thread_ts = state.get("thread_ts")
        error_type = state.get("error")
        error_message = state.get("error_message")
        buffer = self.chat_history_buffer

        buffer.add_message(error_message)
        logger.error(
            f"Error occurred in workflow: {error_type} | channel: {channel} | thread_ts: {thread_ts} | user_message: {state.get('user_message')}"
        )

        return state

    async def run(
        self,
        channel: str,
        thread_ts: str,
        ts: str,
        client_msg_id: str,
        log_channel: str,
        log_thread_ts: str,
        user_message: str,
        thread_id: str,
        user_files: List[dict] = None,
        is_retry: bool = False,
        timeout: int = 180,  # 기본 타임아웃 60초
    ):
        """워크플로우 실행"""
        initial_state: MadbotState = {
            # Slack 메타 정보
            "channel": channel,
            "thread_ts": thread_ts,
            "ts": ts,
            "client_msg_id": client_msg_id,
            "log_channel": log_channel,
            "log_thread_ts": log_thread_ts,
            "thread_id": thread_id,
            # 대화 정보
            "user_message": user_message,
            "user_files": user_files if user_files else [],  # 리듀서로 관리: 빈 리스트로 초기화하고 파일 업로드시 추가
            "chat_history": [],  # 체크포인터로 관리
            "image_history": [],  # 이미지 메타데이터 저장을 위한 빈 리스트 초기화
            "chat_history_summary": None,
            # 이미지 작업 정보
            "target_image_tags": None,
            "target_image_urls": None,
            "width": None,
            "height": None,
            "num_samples": None,
            "provider": None,  # 이미지 생성 프로바이더
            "upscale_option": None,  # 업스케일 배율
            # 워크플로우 결과 정보
            "result_images": None,
            "result_message": None,
            "blocks": None,
            "error": None,
            "error_message": None,
            "is_retry": is_retry,
            # 작업 분류 결과
            "task_type": None,
            "image_task_type": None,
        }

        config = {"configurable": {"thread_id": thread_id}}

        try:
            logger.info(f"워크플로우 실행 시작 - 스레드 ID: {thread_id}")
            async with LangGraphCheckpointerPool.get_checkpointer(create_table=False) as cp:
                app = self.workflow.compile(checkpointer=cp)
                logger.info("워크플로우 컴파일 완료")

                # 체크포인트 히스토리 조회
                try:
                    logger.info(f"체크포인트 히스토리 조회 시도 - 스레드 ID: {thread_id}")
                    checkpoint_tuple = await cp.aget_tuple(config)

                    if checkpoint_tuple is None:
                        logger.info(f"새로운 대화 시작 - 스레드 ID: {thread_id}")
                    else:
                        # 체크포인트에서 기존 state 확인
                        checkpoint_state = checkpoint_tuple.checkpoint.get("channel_values", {})
                        existing_chat_history = checkpoint_state.get("chat_history", [])
                        existing_image_history = checkpoint_state.get("image_history", [])

                        logger.info(
                            f"기존 대화 복원 - 스레드 ID: {thread_id}, "
                            f"채팅 히스토리: {len(existing_chat_history)}개, "
                            f"이미지 히스토리: {len(existing_image_history)}개"
                        )

                        # 복원된 state를 initial_state에 할당
                        if existing_chat_history:
                            initial_state["chat_history"] = existing_chat_history
                        if existing_image_history:
                            initial_state["image_history"] = existing_image_history

                except Exception as e:
                    logger.warning(f"체크포인트 히스토리 조회 실패: {str(e)}")
                    logger.info(f"새로운 대화로 시작 - 스레드 ID: {thread_id}")

                # 워크플로우 실행
                result = await app.ainvoke(initial_state, config=config)
                return result
        except asyncio.TimeoutError:
            logger.error(f"Workflow timeout error - timeout: {timeout}s")
            set_error_state(
                initial_state, "workflow_timeout_error", "요청 처리 시간이 초과되었습니다. 잠시 후 다시 시도해주세요."
            )
            # 사용자에게 메시지 전송
            error_message = initial_state.get("error_message")
            self.client.chat_postMessage(
                channel=initial_state.get("channel"),
                thread_ts=initial_state.get("thread_ts"),
                text=f"요청 처리 중 오류가 발생했습니다:\n{error_message}",
            )
            # 로그 채널에도 전송
            if initial_state.get("log_channel") and initial_state.get("log_thread_ts"):
                self.client.chat_postMessage(
                    channel=initial_state.get("log_channel"),
                    thread_ts=initial_state.get("log_thread_ts"),
                    text=f"워크플로우 오류 발생: {error_message}",
                )
            return initial_state
        except Exception as e:
            logger.error(f"Workflow exception error: {str(e)}", exc_info=True)
            set_error_state(initial_state, "workflow_exception_error", "요청 분석 중 오류가 발생했습니다.")
            initial_state["error_node"] = "workflow_run"
            # 사용자에게 메시지 전송
            error_message = initial_state.get("error_message")
            self.client.chat_postMessage(
                channel=initial_state.get("channel"),
                thread_ts=initial_state.get("thread_ts"),
                text=f"요청 처리 중 오류가 발생했습니다:\n{error_message}",
            )
            # 로그 채널에도 전송
            if initial_state.get("log_channel") and initial_state.get("log_thread_ts"):
                self.client.chat_postMessage(
                    channel=initial_state.get("log_channel"),
                    thread_ts=initial_state.get("log_thread_ts"),
                    text=f"워크플로우 예외 오류 발생: {error_message} | Traceback:\n{str(e)[:200]} ",
                )
            return initial_state
