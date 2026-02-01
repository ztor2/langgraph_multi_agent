"""
Jira Automation Schema Definitions

Google Sheets 기반 지라 티켓 자동화 시스템의 데이터 스키마
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class StoryType(BaseModel):
    """
    스토리 타입 정의

    Google Sheets 'story_types' 시트에서 읽어옴
    각 스토리 타입은 지라 티켓 생성 시 필요한 고정값들을 포함

    시트 컬럼: main_category, story_category, story_name, jira_project, parent_epic, epic_category,
               assignee_account_id, custom_field_id, custom_field_value
    """

    main_category: str = Field(..., description="메인 카테고리 (예: 솔루션, 데이터, 기타)")
    story_category: str = Field(..., description="스토리 카테고리 (예: 자동화솔루션, 데이터시각화)")
    story_name: str = Field(..., description="스토리 타입 이름 (예: 자동입찰솔루션)")
    jira_project: str = Field(..., description="지라 프로젝트 키 (예: DCTC, DCT)")
    parent_epic: Optional[str] = Field(None, description="상위 Epic 키 (예: DCTC-135)")
    epic_category: str = Field(..., description="Epic 카테고리 코드 (예: OP, DS, AI)")
    assignee_account_id: Optional[str] = Field(None, description="담당자 Jira Account ID 또는 이메일")
    custom_field_id: Optional[str] = Field(None, description="커스텀 필드 ID (예: customfield_10229)")
    custom_field_value: Optional[str] = Field(None, description="커스텀 필드 값 (예: OP, DS, AI)")
    working_days: Optional[int] = Field(None, description="업무 소요일 (영업일 기준)")

    class Config:
        json_schema_extra = {
            "example": {
                "main_category": "솔루션",
                "story_category": "자동화솔루션",
                "story_name": "자동입찰솔루션",
                "jira_project": "DCTC",
                "parent_epic": "DCTC-135",
                "epic_category": "OP",
                "assignee_account_id": "jw.kim@madup.com",
                "custom_field_id": "customfield_10229",
                "custom_field_value": "OP",
                "working_days": 5,
            }
        }


class FormField(BaseModel):
    """
    폼 필드 정의

    Google Sheets 'form_fields' 시트에서 읽어옴
    각 스토리 타입에 필요한 입력 필드를 동적으로 정의

    시트 컬럼: story_name, field_order, field_name, field_type, required, field_describtion, placeholder,
               help_image_url, help_link_url, active, options
    """

    story_name: str = Field(..., description="연결된 스토리 이름 (예: 자동입찰솔루션)")
    field_order: int = Field(..., description="필드 표시 순서 (1부터 시작)")
    field_name: str = Field(..., description="필드 이름 (사용자에게 보이는 레이블)")
    field_type: Literal[
        "text", "textarea", "select", "multi_select", "datepicker", "timepicker", "checkboxes", "radio", "file"
    ] = Field(
        ...,
        description="필드 타입 (text, textarea, select, multi_select, datepicker, timepicker, checkboxes, radio, file)",
    )
    required: bool = Field(default=False, description="필수 입력 여부 (기본값: False, 선택사항)")
    field_describtion: Optional[str] = Field(None, description="필드 설명 (힌트 텍스트)")
    placeholder: Optional[str] = Field(None, description="입력 플레이스홀더")
    help_image_url: Optional[str] = Field(None, description="도움말 이미지 URL (비어있으면 이미지 없음)")
    help_link_url: Optional[str] = Field(None, description="도움말 링크 URL (비어있으면 링크 없음)")
    active: bool = Field(True, description="필드 활성화 여부")
    options: Optional[str] = Field(None, description="선택 옵션 (쉼표로 구분, select 타입에서 사용)")

    @property
    def field_label(self) -> str:
        """field_name을 label로 사용"""
        return self.field_name

    @property
    def options_list(self) -> Optional[List[str]]:
        """쉼표로 구분된 옵션 문자열을 리스트로 변환"""
        if self.options:
            return [opt.strip() for opt in self.options.split(",")]
        return None

    class Config:
        json_schema_extra = {
            "example": {
                "story_name": "자동입찰솔루션",
                "field_order": 1,
                "field_name": "구글시트 URL",
                "field_type": "text",
                "required": True,
                "field_describtion": "키워드, 입찰조정 정보가 입력된 구글시트 URL",
                "placeholder": "https://googlesheet.com",
                "active": True,
                "options": None,
            }
        }


class TeamReporterMapping(BaseModel):
    """
    팀 → 지라 보고자 매핑

    Google Sheets 'team_reporter_mapping' 시트에서 읽어옴
    1단계에서 선택한 팀명을 지라 보고자 계정으로 매핑

    시트 컬럼: team_name, jira_reporter_account_id
    """

    team_name: str = Field(..., description="팀 이름 (예: 퍼포먼스팀, 크리에이티브팀)")
    jira_reporter_account_id: str = Field(..., description="지라 보고자 Account ID 또는 이메일 (자동 변환됨)")

    class Config:
        json_schema_extra = {
            "example": {
                "team_name": "퍼포먼스팀",
                "jira_reporter_account_id": "pm@madup.com",
            }
        }


class JiraIssueData(BaseModel):
    """
    지라 이슈 생성 데이터

    Jira API로 전송할 이슈 생성 요청 데이터
    """

    project: str = Field(..., description="프로젝트 키 (예: DCTC)")
    issuetype: str = Field(default="Story", description="이슈 타입 (고정: Story)")
    summary: str = Field(..., description="이슈 제목")
    description: Optional[str] = Field(None, description="이슈 설명")
    parent: Optional[str] = Field(None, description="상위 Epic 키")
    reporter_account_id: Optional[str] = Field(None, description="보고자 Account ID")
    assignee_account_id: Optional[str] = Field(None, description="담당자 Account ID")
    due_date: Optional[str] = Field(None, description="업무 리드타임 (YYYY-MM-DD 형식)")
    custom_fields: Optional[dict] = Field(default_factory=dict, description="커스텀 필드 매핑")

    class Config:
        json_schema_extra = {
            "example": {
                "project": "DCTC",
                "issuetype": "Story",
                "summary": "[OP]삼성화재_자동입찰솔루션_20250121",
                "description": "*구글시트 URL*\nhttps://googlesheet.com/...",
                "parent": "DCTC-135",
                "reporter_account_id": "5b10a2844c20165700ede21g",
                "assignee_account_id": "5b10a2844c20165700ede21g",
                "custom_fields": {"customfield_10318": {"value": "OP"}},
            }
        }


class SlackNotificationData(BaseModel):
    """
    슬랙 알림 데이터

    지라 티켓 생성 후 슬랙으로 전송할 알림 정보
    """

    user_id: str = Field(..., description="요청한 슬랙 유저 ID (태그 및 DM 전송용)")
    user_name: str = Field(..., description="요청한 슬랙 유저 이름")
    team_name: str = Field(..., description="요청한 팀 이름")
    story_type_name: str = Field(..., description="스토리 타입 이름")
    issue_key: str = Field(..., description="생성된 지라 이슈 키 (예: DCTC-1234)")
    issue_url: str = Field(..., description="지라 이슈 URL")
    reporter_name: str = Field(..., description="지라 보고자 이름 (팀명 또는 '자동 할당')")
    jira_project: str = Field(..., description="지라 프로젝트 키 (예: DCTC, DCT)")
    due_date: Optional[str] = Field(None, description="업무 리드타임 (YYYY-MM-DD 형식)")

    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "U12345678",
                "user_name": "홍길동",
                "team_name": "퍼포먼스팀",
                "story_type_name": "자동입찰솔루션",
                "issue_key": "DCTC-1234",
                "issue_url": "https://madup.atlassian.net/browse/DCTC-1234",
                "reporter_name": "퍼포먼스팀",
                "jira_project": "DCTC",
            }
        }


class ConfigValidationError(BaseModel):
    """
    설정 검증 오류

    Google Sheets 설정 검증 시 발견된 오류 정보
    """

    error_type: Literal["duplicate", "missing_reference", "invalid_field", "missing_required"] = Field(
        ..., description="오류 타입"
    )
    message: str = Field(..., description="오류 메시지")
    location: Optional[str] = Field(None, description="오류 발생 위치 (시트명, 행 번호 등)")

    class Config:
        json_schema_extra = {
            "example": {
                "error_type": "duplicate",
                "message": "중복된 story_type_id 발견: STORY_001",
                "location": "story_types 시트, 3번째 행",
            }
        }
