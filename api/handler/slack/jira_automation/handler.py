"""
Jira Automation Slack Handler

/지라요청 슬래시 커맨드 및 모달 인터랙션 처리
"""

import json
import os
import tempfile
from datetime import datetime
from typing import Dict, Optional

import requests
from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.util.jira_client import add_attachment, create_issue, format_custom_field_value, get_issue_url
from api.common.util.logger import log_core, setup_logger
from api.core.jira_automation.config import JiraAutomationConfig
from api.core.jira_automation.form_builder import SlackModalBuilder
from api.core.jira_automation.schema import JiraIssueData, SlackNotificationData

logger = setup_logger(__name__)


@log_core("jira_automation")
def handle_jira_request_command(form, trigger_id, channel_id):
    """
    /지라요청 슬래시 커맨드 처리

    1단계 모달 표시: 팀 선택, 고객사 입력, 작업 분류 선택, 스토리 선택, 리드타임
    """
    user_id = form.get("user_id")

    try:
        client = WebClient(token=get_slack_key()["SLACK_TOKEN"])

        # Google Sheets 설정 로드
        team_mappings = JiraAutomationConfig.get_team_reporter_mappings()
        if not team_mappings:
            client.chat_postEphemeral(
                channel=channel_id,
                user=user_id,
                text="팀 목록을 불러오지 못했어요.\n잠시 후 다시 시도해 주세요.",
            )
            return

        categories_grouped = JiraAutomationConfig.get_categories_grouped()
        if not categories_grouped:
            client.chat_postEphemeral(
                channel=channel_id,
                user=user_id,
                text="업무 분류 목록을 불러오지 못했어요.\n잠시 후 다시 시도해 주세요.",
            )
            return

        # 1단계 모달 생성 및 표시 (채널 정보 포함)
        team_names = [mapping.team_name for mapping in team_mappings]
        modal_view = SlackModalBuilder.build_jira_step1_modal(team_names, categories_grouped, channel_id)
        client.views_open(trigger_id=trigger_id, view=modal_view)

    except Exception as e:
        logger.error(f"Failed to open Jira request modal: {e}", exc_info=True)
        client.chat_postEphemeral(
            channel=channel_id,
            user=user_id,
            text="요청 양식을 여는 중 문제가 발생했어요.\n잠시 후 다시 시도해 주세요.",
        )


def handle_category_select_action(payload: Dict, client: WebClient) -> None:
    """
    카테고리 선택 dispatch_action 처리

    카테고리 선택 시 해당 카테고리의 스토리 목록으로 모달 업데이트
    기존 입력값(팀, 고객사)은 유지
    """
    try:
        view = payload["view"]
        values = view["state"]["values"]

        # 현재 입력된 값 추출 (None 안전 처리)
        team_option = values.get("team_block", {}).get("team_select", {}).get("selected_option")
        team = team_option.get("value") if team_option else None
        client_name = values.get("client_name_block", {}).get("client_name_input", {}).get("value", "")
        category_option = values.get("category_block", {}).get("category_select", {}).get("selected_option")
        selected_category = category_option.get("value") if category_option else None

        # 기존에 선택된 스토리/리드타임이 있으면 유지
        story_option = values.get("story_block", {}).get("story_select", {}).get("selected_option")
        story_name = story_option.get("value") if story_option else None
        due_date = values.get("due_date_block", {}).get("due_date_select", {}).get("selected_date")

        if not selected_category:
            return

        # 캐시에서 설정 로드 (이미 캐시되어 있으므로 빠름)
        # get_stories_by_category가 get_story_types를 호출하면서 캐시 체크함
        stories = JiraAutomationConfig.get_stories_by_category(selected_category)

        # 캐시된 데이터 사용 (추가 Google Sheets 호출 없음)
        team_mappings = JiraAutomationConfig.get_team_reporter_mappings()
        team_names = [mapping.team_name for mapping in team_mappings]
        categories_grouped = JiraAutomationConfig.get_categories_grouped()

        # metadata에서 channel_id 가져오기
        metadata = json.loads(view.get("private_metadata", "{}"))
        channel_id = metadata.get("channel_id")

        # 현재 값 유지용 딕셔너리
        current_values = {
            "team": team,
            "client_name": client_name,
            "story_name": story_name,
            "due_date": due_date,
        }

        # 업데이트된 모달 생성
        updated_modal = SlackModalBuilder.build_jira_step1_modal(
            team_names=team_names,
            categories_grouped=categories_grouped,
            channel_id=channel_id,
            selected_category=selected_category,
            stories=stories,
            current_values=current_values,
        )

        # 모달 업데이트 (hash 없이 - 백그라운드 처리 시 hash가 변경될 수 있음)
        client.views_update(view_id=view["id"], view=updated_modal)

    except Exception as e:
        logger.error(f"Failed to handle category select action: {e}", exc_info=True)


def handle_story_select_action(payload: Dict, client: WebClient) -> None:
    """
    스토리 선택 dispatch_action 처리

    스토리 선택 시 해당 스토리의 working_days 안내 메시지를 표시하도록 모달 업데이트
    기존 입력값(팀, 고객사, 카테고리, 리드타임)은 유지
    """
    try:
        view = payload["view"]
        values = view["state"]["values"]

        # 현재 입력된 값 추출 (None 안전 처리)
        team_option = values.get("team_block", {}).get("team_select", {}).get("selected_option")
        team = team_option.get("value") if team_option else None
        client_name = values.get("client_name_block", {}).get("client_name_input", {}).get("value", "")
        category_option = values.get("category_block", {}).get("category_select", {}).get("selected_option")
        selected_category = category_option.get("value") if category_option else None
        story_option = values.get("story_block", {}).get("story_select", {}).get("selected_option")
        story_name = story_option.get("value") if story_option else None
        due_date = values.get("due_date_block", {}).get("due_date_select", {}).get("selected_date")

        if not story_name or story_name == "_placeholder":
            return

        # 선택된 스토리 정보 조회 (working_days 포함)
        selected_story = JiraAutomationConfig.get_story_by_name(story_name)
        stories = JiraAutomationConfig.get_stories_by_category(selected_category) if selected_category else []

        # 캐시된 데이터 사용 (추가 Google Sheets 호출 없음)
        team_mappings = JiraAutomationConfig.get_team_reporter_mappings()
        team_names = [mapping.team_name for mapping in team_mappings]
        categories_grouped = JiraAutomationConfig.get_categories_grouped()

        # metadata에서 channel_id 가져오기
        metadata = json.loads(view.get("private_metadata", "{}"))
        channel_id = metadata.get("channel_id")

        # 현재 값 유지용 딕셔너리
        current_values = {
            "team": team,
            "client_name": client_name,
            "story_name": story_name,
            "due_date": due_date,
        }

        # 업데이트된 모달 생성 (selected_story 포함하여 working_days 안내 표시)
        updated_modal = SlackModalBuilder.build_jira_step1_modal(
            team_names=team_names,
            categories_grouped=categories_grouped,
            channel_id=channel_id,
            selected_category=selected_category,
            stories=stories,
            current_values=current_values,
            selected_story=selected_story,
        )

        # 모달 업데이트
        client.views_update(view_id=view["id"], view=updated_modal)

    except Exception as e:
        logger.error(f"Failed to handle story select action: {e}", exc_info=True)


def handle_jira_step1_submission(payload: Dict, client: WebClient) -> Optional[Dict]:
    """
    1단계 모달 제출 처리 (통합 버전)

    팀, 고객사, 작업 분류, 스토리, 리드타임 유효성 검증 후 동적 폼 모달로 업데이트
    """
    try:
        values = payload["view"]["state"]["values"]

        # 입력값 추출 (None 안전 처리)
        team_option = values.get("team_block", {}).get("team_select", {}).get("selected_option")
        team = team_option.get("value") if team_option else None
        client_name = values.get("client_name_block", {}).get("client_name_input", {}).get("value", "").strip()
        category_option = values.get("category_block", {}).get("category_select", {}).get("selected_option")
        category = category_option.get("value") if category_option else None
        story_option = values.get("story_block", {}).get("story_select", {}).get("selected_option")
        story_name = story_option.get("value") if story_option else None
        due_date = values.get("due_date_block", {}).get("due_date_select", {}).get("selected_date")

        # 유효성 검증
        if not team:
            return {"response_action": "errors", "errors": {"team_block": "요청 팀을 선택해 주세요."}}
        if not client_name:
            return {"response_action": "errors", "errors": {"client_name_block": "고객사명을 입력해 주세요."}}
        if not category:
            return {"response_action": "errors", "errors": {"category_block": "업무 분류를 선택해 주세요."}}
        if not story_name or story_name == "_placeholder":
            return {"response_action": "errors", "errors": {"story_block": "업무 유형을 선택해 주세요."}}

        # 스토리 타입 및 폼 필드 조회
        story_type = JiraAutomationConfig.get_story_by_name(story_name)
        if not story_type:
            return {
                "response_action": "errors",
                "errors": {"story_block": "선택하신 업무 유형을 찾을 수 없어요. 다시 선택해 주세요."},
            }

        fields = JiraAutomationConfig.get_form_fields(story_name)

        # Step1 metadata에서 channel_id 가져오기
        metadata = json.loads(payload["view"].get("private_metadata", "{}"))
        channel_id = metadata.get("channel_id")

        # 동적 폼 모달 생성 및 업데이트
        form_modal = SlackModalBuilder.build_dynamic_form_modal(
            story_type, fields, team, category, client_name, due_date, channel_id
        )
        return {"response_action": "update", "view": form_modal}

    except Exception as e:
        logger.error(f"Failed to process step1 submission: {e}", exc_info=True)
        return {
            "response_action": "errors",
            "errors": {"category_block": "처리 중 문제가 발생했어요. 잠시 후 다시 시도해 주세요."},
        }


@log_core("jira_automation")
def handle_jira_request_submission(payload: Dict, client: WebClient) -> None:
    """
    2단계 모달 제출 처리 (최종 단계)

    동적 폼 입력값 파싱 → Jira 티켓 생성 → 파일 첨부 → Slack 알림 전송
    """
    try:
        view = payload["view"]
        values = view["state"]["values"]
        user_id = payload["user"]["id"]
        user_name = payload["user"].get("username", "Unknown")

        # 모든 단계의 메타데이터 추출
        metadata = json.loads(view.get("private_metadata", "{}"))
        team = metadata.get("team")
        client_name = metadata.get("client_name")
        story_name = metadata.get("story_name")
        due_date = metadata.get("due_date")

        if not story_name:
            raise ValueError("요청 타입 정보를 찾을 수 없습니다.")

        # 스토리 타입 조회
        story_type = JiraAutomationConfig.get_story_by_name(story_name)
        if not story_type:
            raise ValueError("요청 타입을 찾을 수 없습니다.")

        # 동적 폼 입력값 파싱
        parsed_values = SlackModalBuilder.parse_modal_submission(values)
        reporter_mapping = JiraAutomationConfig.get_reporter_by_team(team) if team else None
        issue_data = _build_jira_issue_data(story_type, parsed_values, client_name, reporter_mapping, due_date)

        # Jira 티켓 생성
        issue_key = create_issue(
            project=issue_data.project,
            summary=issue_data.summary,
            issuetype=issue_data.issuetype,
            description=issue_data.description,
            parent=issue_data.parent,
            reporter_account_id=issue_data.reporter_account_id,
            assignee_account_id=issue_data.assignee_account_id,
            due_date=issue_data.due_date,
            custom_fields=issue_data.custom_fields,
        )
        logger.info(f"Jira issue created: {issue_key}")

        # Slack 파일을 Jira에 첨부
        _attach_files_to_issue(client, issue_key, parsed_values)

        # Slack 채널 알림 전송 (TF 그룹 멘션)
        notification_data = SlackNotificationData(
            user_id=user_id,
            user_name=user_name,
            team_name=team or "알 수 없음",
            story_type_name=story_type.story_name,
            issue_key=issue_key,
            issue_url=get_issue_url(issue_key),
            reporter_name=team if reporter_mapping else "자동 할당",
            jira_project=story_type.jira_project,
            due_date=due_date,
        )
        _send_success_notification(client, notification_data)

    except Exception as e:
        logger.error(f"Failed to create Jira ticket: {e}", exc_info=True)
        # 백그라운드 태스크이므로 채널에 에러 메시지 전송
        user_id = payload.get("user", {}).get("id")
        metadata = json.loads(view.get("private_metadata", "{}"))
        channel_id = metadata.get("channel_id")

        if channel_id and user_id:
            try:
                # 채널에 ephemeral 메시지 전송 (사용자에게만 보임)
                client.chat_postEphemeral(
                    channel=channel_id,
                    user=user_id,
                    text="지라 티켓 생성 중 문제가 발생했어요.\n잠시 후 다시 시도하시거나,\n문제가 계속되면 데컨팀에 문의해 주세요.",
                )
            except Exception as msg_error:
                logger.error(f"Failed to send error message: {msg_error}", exc_info=True)


def _build_jira_issue_data(
    story_type, parsed_values: Dict, client_name: str, reporter_mapping, due_date: str = None
) -> JiraIssueData:
    """
    Jira 이슈 생성 데이터 구성

    Args:
        story_type: 스토리 타입 정보
        parsed_values: 동적 폼 입력값 (필드명: 값)
        client_name: 고객사 이름
        reporter_mapping: 팀-보고자 매핑 정보
        due_date: 업무 리드타임 (YYYY-MM-DD)

    Returns:
        JiraIssueData: Jira API 요청 데이터
    """
    # 요약: [Epic카테고리]고객사_작업명_날짜
    creation_date = datetime.now().strftime("%Y%m%d")
    summary = f"[{story_type.epic_category}]{client_name}_{story_type.story_name}_{creation_date}"

    # 설명: 동적 폼 필드값 포맷팅
    description_lines = []
    for field_name, field_value in parsed_values.items():
        if isinstance(field_value, dict) and "file_ids" in field_value:
            # 파일 필드
            file_names = field_value.get("file_names", [])
            if file_names:
                description_lines.append(f"*{field_name}*")
                description_lines.append(f"{', '.join(file_names)} (첨부 파일)\n")
        else:
            # 일반 필드
            description_lines.append(f"*{field_name}*")
            description_lines.append(f"{field_value}\n")

    description = "\n".join(description_lines)

    # 커스텀 필드 처리
    custom_fields = {}
    if story_type.custom_field_id and story_type.custom_field_value:
        formatted_value = format_custom_field_value(story_type.custom_field_id, story_type.custom_field_value)
        custom_fields[story_type.custom_field_id] = formatted_value

    return JiraIssueData(
        project=story_type.jira_project,
        summary=summary,
        issuetype="Story",
        description=description,
        parent=story_type.parent_epic,
        reporter_account_id=reporter_mapping.jira_reporter_account_id if reporter_mapping else None,
        assignee_account_id=story_type.assignee_account_id,
        due_date=due_date,
        custom_fields=custom_fields if custom_fields else None,
    )


def _send_success_notification(client: WebClient, notification_data: SlackNotificationData) -> None:
    """
    Jira 티켓 생성 성공 알림 전송

    담당 TF 그룹 멘션 포함하여 채널에 알림 메시지 전송
    - DCTC 프로젝트: @dc_core 멘션
    - DCT 프로젝트: @dc_function 멘션
    """
    try:
        config = get_config()

        # 프로젝트별 담당 TF 그룹 결정
        tf_mention = (
            config.JIRA_SLACK_GROUP_DC_CORE
            if notification_data.jira_project == "DCTC"
            else config.JIRA_SLACK_GROUP_DC_FUNCTION
        )

        notification_channel = config.JIRA_NOTIFICATION_CHANNEL_ID

        message_blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"<@{notification_data.user_id}>님의 지라 요청이 생성되었습니다.\n담당 TF: {tf_mention}",
                },
            },
            {"type": "divider"},
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*요청 업무*\n{notification_data.story_type_name}"},
                    {"type": "mrkdwn", "text": f"*요청 팀*\n{notification_data.team_name}"},
                    {
                        "type": "mrkdwn",
                        "text": f"*지라 티켓 링크*\n<{notification_data.issue_url}|{notification_data.issue_key}>",
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*리드타임*\n{notification_data.due_date or '미지정'}",
                    },
                ],
            },
        ]

        # text 파라미터에도 멘션 포함 (fallback 및 알림용)
        notification_text = (
            f"<@{notification_data.user_id}>님의 지라 요청이 생성되었습니다. "
            f"담당 TF: {tf_mention} | 티켓: {notification_data.issue_key}"
        )

        client.chat_postMessage(
            channel=notification_channel,
            text=notification_text,
            blocks=message_blocks,
        )

    except Exception as e:
        logger.error(f"Failed to send Slack notification: {e}", exc_info=True)


def _attach_files_to_issue(client: WebClient, issue_key: str, parsed_values: Dict) -> None:
    """
    Slack 파일을 Jira 이슈에 첨부

    Slack에서 파일 다운로드 → 임시 저장 → Jira 업로드 → 임시 파일 삭제
    재시도 로직 포함 (최대 3회)
    """
    attached_count = 0
    try:
        slack_token = get_slack_key()["SLACK_TOKEN"]

        for field_name, field_value in parsed_values.items():
            if not isinstance(field_value, dict) or "file_ids" not in field_value:
                continue

            file_ids = field_value.get("file_ids", [])
            file_names = field_value.get("file_names", [])

            for file_id, file_name in zip(file_ids, file_names):
                temp_file_path = None
                try:
                    # Slack 파일 정보 조회
                    file_info = client.files_info(file=file_id)

                    if not file_info.get("ok"):
                        error_msg = file_info.get("error", "Unknown error")
                        logger.error(f"Slack API error for file {file_name}: {error_msg}")
                        continue

                    # 다운로드 URL 추출
                    file_data = file_info.get("file")
                    if not file_data:
                        logger.error(f"No file data in Slack API response for {file_name}")
                        continue

                    download_url = file_data.get("url_private_download") or file_data.get("url_private")
                    if not download_url:
                        logger.error(f"No download URL for file {file_name}. Available keys: {list(file_data.keys())}")
                        continue

                    # 파일 확장자 추출
                    file_ext = ""
                    if "." in file_name:
                        file_ext = file_name[file_name.rfind(".") :]

                    # Slack에서 파일 다운로드 (재시도 로직)
                    headers = {"Authorization": f"Bearer {slack_token}"}
                    max_retries = 3
                    download_success = False

                    for retry in range(max_retries):
                        try:
                            response = requests.get(download_url, headers=headers, stream=True, timeout=60)

                            if response.status_code != 200:
                                if retry == max_retries - 1:
                                    logger.error(f"Failed to download {file_name}: HTTP {response.status_code}")
                                continue

                            # 임시 파일로 저장
                            with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as temp_file:
                                for chunk in response.iter_content(chunk_size=8192):
                                    if chunk:
                                        temp_file.write(chunk)
                                temp_file_path = temp_file.name

                            download_success = True
                            break

                        except (requests.exceptions.RequestException, Exception) as download_error:
                            if retry == max_retries - 1:
                                logger.error(
                                    f"Failed to download {file_name} after {max_retries} attempts: {download_error}"
                                )
                            else:
                                import time

                                time.sleep(1)  # 1초 대기 후 재시도

                    if not download_success:
                        continue

                    # Jira에 파일 첨부 (원본 파일명 유지)
                    add_attachment(issue_key, temp_file_path, filename=file_name)
                    attached_count += 1

                except Exception as e:
                    logger.error(f"Failed to attach file {file_name}: {e}", exc_info=True)
                    continue

                finally:
                    # 임시 파일 정리
                    if temp_file_path:
                        try:
                            os.unlink(temp_file_path)
                        except OSError:
                            pass

    except Exception as e:
        logger.error(f"Failed to attach files to {issue_key}: {e}", exc_info=True)
