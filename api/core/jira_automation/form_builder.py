"""
Slack Modal Form Builder

Google Sheets 기반 동적 Slack 모달 생성
"""

from typing import Dict, List, Optional

from api.common.util.logger import setup_logger
from api.core.jira_automation.schema import FormField, StoryType

logger = setup_logger(__name__)


class SlackModalBuilder:
    """
    Slack Block Kit 기반 동적 모달 생성 클래스

    Google Sheets의 설정을 기반으로 Slack 모달을 동적으로 생성
    """

    @staticmethod
    def build_jira_step1_modal(
        team_names: List[str],
        categories_grouped: Dict[str, List[str]],
        channel_id: str = None,
        selected_category: str = None,
        stories: List[StoryType] = None,
        current_values: Dict = None,
        selected_story: StoryType = None,
    ) -> Dict:
        """
        1단계 (통합): 팀 + 고객사 + 작업분류 + 스토리 + 리드타임 입력 모달

        dispatch_action을 사용하여 카테고리 선택 시 스토리 옵션을 동적으로 업데이트

        Args:
            team_names: 팀 이름 목록
            categories_grouped: main_category로 그룹핑된 카테고리 {main_category: [story_category, ...]}
            channel_id: 슬래시 커맨드가 실행된 채널 ID
            selected_category: 선택된 카테고리 (dispatch_action 후 업데이트 시 사용)
            stories: 선택된 카테고리의 스토리 목록 (dispatch_action 후 업데이트 시 사용)
            current_values: 현재 입력된 값들 (dispatch_action 후 유지용)
            selected_story: 선택된 스토리 타입 (working_days 안내 표시용)

        Returns:
            Dict: Slack 모달 view 객체
        """
        import json

        logger.debug(f"Building step1 modal: {len(team_names)} teams, {len(categories_grouped)} category groups")

        # 팀 옵션
        team_options = [{"text": {"type": "plain_text", "text": team}, "value": team} for team in team_names]

        # 카테고리 옵션 그룹 (main_category로 그룹핑)
        category_option_groups = []
        for main_category, categories in categories_grouped.items():
            option_group = {
                "label": {"type": "plain_text", "text": main_category},
                "options": [{"text": {"type": "plain_text", "text": cat}, "value": cat} for cat in categories],
            }
            category_option_groups.append(option_group)

        # private_metadata에 채널 정보 저장
        metadata = {}
        if channel_id:
            metadata["channel_id"] = channel_id

        # 팀 선택 element (현재 값 유지)
        team_element = {
            "type": "static_select",
            "action_id": "team_select",
            "options": team_options,
            "placeholder": {"type": "plain_text", "text": "요청 팀명 선택"},
        }
        if current_values and current_values.get("team"):
            team_element["initial_option"] = {
                "text": {"type": "plain_text", "text": current_values["team"]},
                "value": current_values["team"],
            }

        # 고객사 입력 element (현재 값 유지)
        client_element = {
            "type": "plain_text_input",
            "action_id": "client_name_input",
            "placeholder": {"type": "plain_text", "text": "예: 삼성화재, 무신사 등"},
        }
        if current_values and current_values.get("client_name"):
            client_element["initial_value"] = current_values["client_name"]

        # 카테고리 선택 element (dispatch_action 설정)
        category_element = {
            "type": "static_select",
            "action_id": "category_select",
            "option_groups": category_option_groups,
            "placeholder": {"type": "plain_text", "text": "업무 분류 선택"},
        }
        # 선택된 카테고리가 있으면 initial_option 설정
        if selected_category:
            category_element["initial_option"] = {
                "text": {"type": "plain_text", "text": selected_category},
                "value": selected_category,
            }

        # 스토리 선택 element (카테고리 선택 여부에 따라 옵션 설정)
        if selected_category and stories:
            # 카테고리가 선택된 경우: 해당 카테고리의 스토리 옵션 표시
            story_options = [
                {"text": {"type": "plain_text", "text": st.story_name}, "value": st.story_name} for st in stories
            ]
            story_element = {
                "type": "static_select",
                "action_id": "story_select",
                "placeholder": {"type": "plain_text", "text": "업무 유형 선택"},
                "options": story_options,
            }
            # 선택된 스토리가 있으면 유지
            if current_values and current_values.get("story_name"):
                story_names = [st.story_name for st in stories]
                if current_values["story_name"] in story_names:
                    story_element["initial_option"] = {
                        "text": {"type": "plain_text", "text": current_values["story_name"]},
                        "value": current_values["story_name"],
                    }
        else:
            # 카테고리 미선택: placeholder 옵션으로 표시
            story_element = {
                "type": "static_select",
                "action_id": "story_select",
                "placeholder": {"type": "plain_text", "text": "업무 분류를 먼저 선택해주세요"},
                "options": [
                    {"text": {"type": "plain_text", "text": "업무 분류를 먼저 선택해주세요"}, "value": "_placeholder"}
                ],
            }

        # working_days 안내 메시지 생성 (스토리 선택 시)
        working_days_hint = None
        if selected_story and selected_story.working_days:
            working_days_hint = (
                f":calendar: 이 업무는 영업일 기준 약 {selected_story.working_days}일 이상 소요돼요. "
                f"희망 완료일 설정 시 참고해 주세요."
            )

        # 업무 리드타임 element
        due_date_element = {
            "type": "datepicker",
            "action_id": "due_date_select",
            "placeholder": {"type": "plain_text", "text": "날짜 선택"},
        }
        if current_values and current_values.get("due_date"):
            due_date_element["initial_date"] = current_values["due_date"]

        blocks = [
            # 안내 문구
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": ":wave: 데이터컨설팅팀 업무 요청 양식이에요.\n문의는 '그 외' 혹은 업무 별 '문의' 옵션을 선택해 주세요!",
                },
            },
            # 가이드 버튼 (우측 정렬)
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": " "},
                "accessory": {
                    "type": "button",
                    "text": {"type": "plain_text", "text": ":book: 가이드 보기", "emoji": True},
                    "url": "https://www.notion.so/19d5e014a29480f98d9bd1046b2ffebe",
                    "action_id": "open_guide_button",
                },
            },
            {"type": "divider"},
            # 팀 선택
            {
                "type": "input",
                "block_id": "team_block",
                "element": team_element,
                "label": {"type": "plain_text", "text": "요청 팀"},
                "hint": {"type": "plain_text", "text": "요청하시는 분이 소속된 팀을 선택해 주세요."},
            },
            # 고객사 이름 입력
            {
                "type": "input",
                "block_id": "client_name_block",
                "element": client_element,
                "label": {"type": "plain_text", "text": "고객사"},
                "hint": {"type": "plain_text", "text": "업무와 관련된 광고주/고객사명을 입력해 주세요."},
            },
            # 작업 분류 선택 (dispatch_action으로 스토리 목록 동적 업데이트)
            {
                "type": "input",
                "block_id": "category_block",
                "dispatch_action": True,
                "element": category_element,
                "label": {"type": "plain_text", "text": "업무 분류"},
                "hint": {
                    "type": "plain_text",
                    "text": "먼저 업무 분류를 선택해 주세요.\n선택하시면 아래 '업무 유형'에서 세부 항목을 고르실 수 있어요.",
                },
            },
            # 스토리 선택 (항상 표시, 카테고리 선택 시 옵션 업데이트, dispatch_action으로 working_days 안내)
            {
                "type": "input",
                "block_id": "story_block",
                "dispatch_action": True,
                "element": story_element,
                "label": {"type": "plain_text", "text": "업무 유형"},
                "hint": {"type": "plain_text", "text": "구체적인 업무 유형을 선택해 주세요."},
            },
        ]

        # working_days 안내 context block 추가 (스토리 선택 시)
        if working_days_hint:
            blocks.append(
                {
                    "type": "context",
                    "block_id": "working_days_hint_block",
                    "elements": [{"type": "mrkdwn", "text": working_days_hint}],
                }
            )

        # 업무 리드타임 (항상 표시)
        due_date_hint_text = (
            ":warning: 업무 우선순위에 따라 일정이 조정될 수 있어요.\n" "오류 확인 외 업무는 당일 요청이 불가해요."
        )
        blocks.append(
            {
                "type": "input",
                "block_id": "due_date_block",
                "element": due_date_element,
                "label": {"type": "plain_text", "text": "희망 완료일"},
                "hint": {"type": "plain_text", "text": due_date_hint_text},
                "optional": True,
            }
        )

        modal_view = {
            "type": "modal",
            "callback_id": "step1_submit",
            "title": {"type": "plain_text", "text": "데이터컨설팅 팀 업무 요청"},
            "submit": {"type": "plain_text", "text": "다음"},
            "close": {"type": "plain_text", "text": "취소"},
            "private_metadata": json.dumps(metadata) if metadata else "",
            "blocks": blocks,
        }

        logger.debug("Step1 modal built successfully")
        return modal_view

    @staticmethod
    def build_dynamic_form_modal(
        story_type: StoryType,
        fields: List[FormField],
        team: str,
        category: str,
        client_name: str,
        due_date: str = None,
        channel_id: str = None,
    ) -> Dict:
        """
        2단계: 동적 입력 폼 모달 생성 (시트 기반)

        Args:
            story_type: 선택된 스토리 타입
            fields: 폼 필드 목록 (field_order로 정렬됨)
            team: 선택된 팀
            category: 선택된 카테고리
            client_name: 고객사 이름
            due_date: 업무 리드타임 (YYYY-MM-DD 형식, optional)
            channel_id: 슬래시 커맨드가 실행된 채널 ID

        Returns:
            Dict: Slack 모달 view 객체
        """
        import json

        blocks = []

        # 안내 문구
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": ":memo: *거의 다 됐어요!*\n"
                    "상세 정보를 입력 후 제출해 주세요.\n"
                    "제출하시면 지라 티켓이 자동 생성되고 담당자에게 알림이 전송돼요.",
                },
            }
        )
        blocks.append({"type": "divider"})

        # 시트의 각 필드를 Slack Block으로 변환
        field_added_count = 0
        for field in fields:
            try:
                # 입력 블록 추가 (field_describtion은 hint로 포함)
                block = SlackModalBuilder._field_to_block(field)
                blocks.append(block)
                field_added_count += 1

                # Rich content 헬퍼 블록 추가 (이미지 또는 링크가 있는 경우)
                # 입력 필드 다음에 표시됨
                help_blocks = SlackModalBuilder._build_help_block(field)
                if help_blocks:
                    blocks.extend(help_blocks)  # 리스트이므로 extend 사용
            except Exception as e:
                logger.error(
                    f"Failed to convert field to block: {field.field_name}, type: {field.field_type}, error: {e}",
                    exc_info=True,
                )
                # 에러 발생 시 해당 필드 스킵하고 계속 진행
                continue

        # 필드가 하나도 없으면 기본 설명 입력 필드 추가
        if field_added_count == 0:
            logger.warning(
                f"No fields configured for story: {story_type.story_name}. Adding default description field."
            )
            blocks.append(
                {
                    "type": "input",
                    "block_id": "description_block",
                    "element": {
                        "type": "plain_text_input",
                        "action_id": "description_input",
                        "multiline": True,
                        "placeholder": {"type": "plain_text", "text": "업무에 대한 상세 설명을 입력해주세요."},
                    },
                    "label": {"type": "plain_text", "text": "업무 설명"},
                }
            )

        # metadata에 팀, 카테고리, 고객사, 스토리, 업무 리드타임, 채널 정보 저장
        metadata_dict = {
            "team": team,
            "category": category,
            "client_name": client_name,
            "story_name": story_type.story_name,
            "due_date": due_date,
        }
        if channel_id:
            metadata_dict["channel_id"] = channel_id
        metadata = json.dumps(metadata_dict)

        modal_view = {
            "type": "modal",
            "callback_id": "submit_jira_request",
            "private_metadata": metadata,
            "title": {"type": "plain_text", "text": "업무 요청 상세 정보"},
            "submit": {"type": "plain_text", "text": "요청하기"},
            "close": {"type": "plain_text", "text": "취소"},
            "blocks": blocks,
        }

        logger.debug("Dynamic form modal built successfully")
        return modal_view

    @staticmethod
    def _build_help_block(field: FormField) -> Optional[List[Dict]]:
        """
        Rich content 헬퍼 블록 생성 (이미지 + 링크)

        Args:
            field: 폼 필드 정의

        Returns:
            Optional[List[Dict]]: Slack block 리스트 (이미지/링크가 없으면 None)
        """
        # 이미지나 링크가 없으면 헬퍼 블록 생성 안함
        has_image = field.help_image_url and field.help_image_url.strip()
        has_link = field.help_link_url and field.help_link_url.strip()

        if not has_image and not has_link:
            return None

        blocks = []

        # 이미지가 있으면 image block으로 추가 (왼쪽 정렬)
        if has_image:
            blocks.append(
                {"type": "image", "image_url": field.help_image_url, "alt_text": f"{field.field_name} 도움말 이미지"}
            )

        # 링크가 있으면 context block으로 URL만 표시
        if has_link:
            blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"📎 <{field.help_link_url}>"}]})

        return blocks

    @staticmethod
    def _field_to_block(field: FormField) -> Dict:
        """
        FormField를 Slack Block Kit 블록으로 변환

        Args:
            field: 폼 필드 정의

        Returns:
            Dict: Slack input block
        """
        block_id = f"{field.field_name}_block"
        action_id = f"{field.field_name}_action"

        # field_type별로 element 생성
        if field.field_type == "text":
            element = {
                "type": "plain_text_input",
                "action_id": action_id,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}

        elif field.field_type == "textarea":
            element = {
                "type": "plain_text_input",
                "action_id": action_id,
                "multiline": True,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}

        elif field.field_type == "select":
            if not field.options_list:
                raise ValueError(f"Field {field.field_name}: select type requires options")

            options = [{"text": {"type": "plain_text", "text": opt}, "value": opt} for opt in field.options_list]

            element = {
                "type": "static_select",
                "action_id": action_id,
                "options": options,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}
            else:
                element["placeholder"] = {"type": "plain_text", "text": "선택"}

        elif field.field_type == "multi_select":
            if not field.options_list:
                raise ValueError(f"Field {field.field_name}: multi_select type requires options")

            options = [{"text": {"type": "plain_text", "text": opt}, "value": opt} for opt in field.options_list]

            element = {
                "type": "multi_static_select",
                "action_id": action_id,
                "options": options,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}
            else:
                element["placeholder"] = {"type": "plain_text", "text": "선택 (복수 선택 가능)"}

        elif field.field_type == "datepicker":
            element = {
                "type": "datepicker",
                "action_id": action_id,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}

        elif field.field_type == "timepicker":
            element = {
                "type": "timepicker",
                "action_id": action_id,
            }
            if field.placeholder:
                element["placeholder"] = {"type": "plain_text", "text": field.placeholder}

        elif field.field_type == "checkboxes":
            if not field.options_list:
                raise ValueError(f"Field {field.field_name}: checkboxes type requires options")

            options = [{"text": {"type": "plain_text", "text": opt}, "value": opt} for opt in field.options_list]

            element = {
                "type": "checkboxes",
                "action_id": action_id,
                "options": options,
            }

        elif field.field_type == "radio":
            if not field.options_list:
                raise ValueError(f"Field {field.field_name}: radio type requires options")

            options = [{"text": {"type": "plain_text", "text": opt}, "value": opt} for opt in field.options_list]

            element = {
                "type": "radio_buttons",
                "action_id": action_id,
                "options": options,
            }

        elif field.field_type == "file":
            # Slack file_input 엘리먼트 사용
            element = {
                "type": "file_input",
                "action_id": action_id,
                "max_files": 10,  # 최대 10개 파일
            }
            # filetypes 옵션이 있으면 적용 (예: pdf, jpg, png 등)
            if field.options_list:
                element["filetypes"] = field.options_list

        else:
            # 지원하지 않는 타입은 기본 텍스트로 처리
            logger.warning(f"Unsupported field type: {field.field_type}, using text input instead")
            element = {
                "type": "plain_text_input",
                "action_id": action_id,
            }

        # input block 생성
        block = {
            "type": "input",
            "block_id": block_id,
            "optional": not field.required,
            "element": element,
            "label": {"type": "plain_text", "text": field.field_label},
        }

        # field_describtion이 있으면 hint 추가 (입력 필드 아래에 표시됨)
        if field.field_describtion:
            block["hint"] = {"type": "plain_text", "text": field.field_describtion}

        return block

    @staticmethod
    def parse_modal_submission(values: Dict) -> Dict:
        """
        Slack 모달 제출 데이터 파싱

        Args:
            values: payload["view"]["state"]["values"]

        Returns:
            Dict: 파싱된 입력값 딕셔너리 {field_name: value}
        """
        logger.debug("Parsing modal submission values")
        parsed = {}

        for block_id, block_data in values.items():
            # block_id에서 field_name 추출 (예: "campaign_name_block" -> "campaign_name")
            field_name = block_id.replace("_block", "")

            for action_id, action_data in block_data.items():
                value_type = action_data.get("type")

                if value_type == "plain_text_input":
                    parsed[field_name] = action_data.get("value")

                elif value_type == "static_select":
                    selected = action_data.get("selected_option")
                    parsed[field_name] = selected["value"] if selected else None

                elif value_type == "multi_static_select":
                    selected_options = action_data.get("selected_options", [])
                    if selected_options:
                        # 선택된 값들을 리스트로 저장
                        parsed[field_name] = [opt["value"] for opt in selected_options]
                    else:
                        parsed[field_name] = []

                elif value_type == "checkboxes":
                    selected_options = action_data.get("selected_options", [])
                    if selected_options:
                        parsed[field_name] = [opt["value"] for opt in selected_options]
                    else:
                        parsed[field_name] = []

                elif value_type == "radio_buttons":
                    selected = action_data.get("selected_option")
                    parsed[field_name] = selected["value"] if selected else None

                elif value_type == "datepicker":
                    parsed[field_name] = action_data.get("selected_date")

                elif value_type == "timepicker":
                    parsed[field_name] = action_data.get("selected_time")

                elif value_type == "file_input":
                    # 파일 업로드 처리 - files 배열에서 파일 정보 추출
                    files = action_data.get("files", [])
                    if files:
                        # 파일 ID 리스트로 저장 (나중에 Jira에 첨부할 때 사용)
                        file_ids = [f.get("id") for f in files]
                        file_names = [f.get("name") for f in files]
                        parsed[field_name] = {"file_ids": file_ids, "file_names": file_names, "file_count": len(files)}
                        logger.debug(f"Parsed {len(files)} files for field: {field_name}")
                    else:
                        parsed[field_name] = None

                else:
                    logger.warning(f"Unknown action type: {value_type} for field: {field_name}")
                    parsed[field_name] = str(action_data.get("value", ""))

        logger.debug(f"Parsed {len(parsed)} fields from modal submission")
        return parsed
