"""
Jira API Client Utility

Atlassian Jira Cloud API 연동을 위한 유틸리티 함수
"""

from typing import Dict, List, Optional

from atlassian import Jira

from api.common.util.aws_parameter_store import get_parameter_by_key
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)

# Jira 설정
JIRA_URL = "https://madup.atlassian.net"

# 프로젝트별 이슈 타입 매핑 (ID 사용)
# Jira Cloud에서 일부 프로젝트는 이슈 타입 이름 대신 ID를 사용해야 함
PROJECT_ISSUE_TYPE_MAPPING = {
    # DCT 프로젝트: 이슈 타입 ID 사용
    "DCT": {
        "Story": "10001",  # 스토리
        "Bug": "10004",  # 버그
        "Epic": "10000",  # 에픽
        "Task": "10002",  # 작업
        "Sub-task": "10003",  # 하위 작업
    },
    # DCTC 프로젝트: 이슈 타입 ID 사용 (한글)
    "DCTC": {
        "Story": "10390",  # 스토리
        "Bug": "10389",  # 버그
        "Epic": "10391",  # 에픽
        "Task": "10388",  # 작업
        "Sub-task": "10392",  # 하위 작업
    },
    # 다른 프로젝트: 영문 이슈 타입 이름 사용 (기본값)
}


def _map_issue_type(project: str, issuetype: str):
    """
    프로젝트별 이슈 타입 매핑

    일부 프로젝트는 이슈 타입 ID를 사용하므로 자동 매핑

    Args:
        project: 프로젝트 키 (예: DCT, DCTC)
        issuetype: 영문 이슈 타입 (예: Story, Bug)

    Returns:
        dict or str: 매핑된 이슈 타입 (ID 또는 이름)
                     ID 사용 시: {"id": "10001"}
                     이름 사용 시: {"name": "Story"}
    """
    # 프로젝트별 매핑이 있으면 사용
    if project in PROJECT_ISSUE_TYPE_MAPPING:
        mapping = PROJECT_ISSUE_TYPE_MAPPING[project]
        mapped_value = mapping.get(issuetype, issuetype)

        # 숫자면 ID로 간주
        if isinstance(mapped_value, str) and mapped_value.isdigit():
            return {"id": mapped_value}
        else:
            return {"name": mapped_value}

    # 매핑이 없으면 이름으로 반환
    return {"name": issuetype}


def get_jira_client() -> Jira:
    """
    Jira 클라이언트 생성

    AWS Parameter Store에서 API 토큰을 가져와서 Jira 클라이언트 초기화

    Returns:
        Jira: 인증된 Jira 클라이언트

    Raises:
        Exception: API 토큰 로드 또는 클라이언트 초기화 실패 시
    """
    try:
        # AWS Parameter Store에서 Jira 인증 정보 가져오기
        api_token = get_parameter_by_key("/common-jira-token")

        # Jira Cloud는 username (이메일)과 API token이 필요
        # username은 API 토큰을 생성한 사용자의 이메일 주소
        try:
            username = get_parameter_by_key("common-jira-username")
        except:
            # username이 없으면 에러 발생
            logger.error("Jira username not found in Parameter Store. Please add 'common-jira-username'")
            raise ValueError("Jira username is required. Add 'common-jira-username' to Parameter Store")

        # Jira 클라이언트 초기화 (username + token 방식)
        jira = Jira(
            url=JIRA_URL,
            username=username,
            password=api_token,  # API 토큰을 password로 전달
            cloud=True,
        )

        logger.debug(f"Jira client initialized: {JIRA_URL} (user: {username})")
        return jira

    except Exception as e:
        logger.error(f"Failed to initialize Jira client: {e}")
        raise


def create_issue(
    project: str,
    summary: str,
    issuetype: str = "Story",
    description: Optional[str] = None,
    parent: Optional[str] = None,
    reporter_account_id: Optional[str] = None,
    assignee_account_id: Optional[str] = None,
    due_date: Optional[str] = None,
    custom_fields: Optional[Dict] = None,
) -> str:
    """
    Jira 이슈 생성

    Args:
        project: 프로젝트 키 (예: DCTC, DCT)
        summary: 이슈 제목
        issuetype: 이슈 타입 (기본값: Story)
        description: 이슈 설명
        parent: 상위 Epic 키 (예: DCTC-123)
        reporter_account_id: 보고자 Jira Account ID 또는 이메일 (자동 변환됨)
        assignee_account_id: 담당자 Jira Account ID 또는 이메일 (자동 변환됨)
        due_date: 업무 리드타임 (YYYY-MM-DD 형식)
        custom_fields: 커스텀 필드 딕셔너리

    Returns:
        str: 생성된 이슈 키 (예: DCTC-1234)

    Raises:
        Exception: 이슈 생성 실패 시
    """
    try:
        jira = get_jira_client()

        # 프로젝트별 이슈 타입 매핑 (ID 또는 이름)
        issuetype_field = _map_issue_type(project, issuetype)
        logger.debug(f"Issue type mapping: {issuetype} -> {issuetype_field} (project: {project})")

        # 필수 필드
        fields = {
            "project": {"key": project},
            "summary": summary,
            "issuetype": issuetype_field,  # {"id": "10001"} 또는 {"name": "Story"}
        }

        # 선택 필드
        if description:
            fields["description"] = description

        if parent:
            fields["parent"] = {"key": parent}

        # 보고자 (이메일 → accountId 자동 변환)
        if reporter_account_id:
            resolved_reporter_id = resolve_user_identifier(reporter_account_id)
            if resolved_reporter_id:
                fields["reporter"] = {"accountId": resolved_reporter_id}
            else:
                logger.warning(f"Could not resolve reporter identifier: {reporter_account_id}")

        # 담당자 (이메일 → accountId 자동 변환)
        if assignee_account_id:
            resolved_assignee_id = resolve_user_identifier(assignee_account_id)
            if resolved_assignee_id:
                fields["assignee"] = {"accountId": resolved_assignee_id}
            else:
                logger.warning(f"Could not resolve assignee identifier: {assignee_account_id}")

        if due_date:
            fields["duedate"] = due_date  # Jira API는 "duedate" 필드 사용 (YYYY-MM-DD 형식)

        # 커스텀 필드 추가
        if custom_fields:
            fields.update(custom_fields)

        # 이슈 생성
        try:
            response = jira.create_issue(fields=fields)
            issue_key = response["key"]
            return issue_key
        except Exception as api_error:
            # HTTP 에러인 경우 응답 내용 추출
            error_details = str(api_error)
            if hasattr(api_error, "response") and api_error.response is not None:
                try:
                    error_json = api_error.response.json()
                    error_details = f"Jira API Error: {error_json}"
                except:
                    error_details = (
                        f"Jira API Error (status {api_error.response.status_code}): {api_error.response.text}"
                    )
            logger.error(f"Failed to create Jira issue: {error_details}")
            logger.error(f"Fields sent: {fields}")
            raise Exception(error_details)

    except Exception as e:
        logger.error(f"Failed to create Jira issue: {e}", exc_info=True)
        raise


def add_attachment(issue_key: str, file_path: str, filename: Optional[str] = None) -> Dict:
    """
    Jira 이슈에 파일 첨부

    Args:
        issue_key: 이슈 키 (예: DCTC-1234)
        file_path: 첨부할 파일 경로
        filename: Jira에 표시될 파일명 (None이면 file_path의 basename 사용)
                 atlassian-python-api는 파일명 변경을 지원하지 않으므로
                 원본 파일명을 유지하려면 임시 파일을 원하는 이름으로 복사 필요

    Returns:
        Dict: 첨부 결과

    Raises:
        Exception: 파일 첨부 실패 시
    """
    import os
    import shutil
    import tempfile

    temp_file_path = None

    try:
        jira = get_jira_client()

        # 파일명을 변경하려면 임시 파일로 복사
        if filename and os.path.basename(file_path) != filename:
            # 원하는 파일명으로 임시 파일 생성
            temp_dir = tempfile.gettempdir()
            temp_file_path = os.path.join(temp_dir, filename)
            shutil.copy2(file_path, temp_file_path)
            actual_file_path = temp_file_path
        else:
            actual_file_path = file_path

        # atlassian-python-api는 파일 경로를 직접 받음
        response = jira.add_attachment(issue_key, actual_file_path)
        return response

    except Exception as e:
        logger.error(f"Failed to add attachment to {issue_key}: {e}", exc_info=True)
        raise

    finally:
        # 임시 파일 정리
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.unlink(temp_file_path)
            except OSError:
                pass


def get_account_id_by_email(email: str) -> Optional[str]:
    """
    이메일로 Jira Account ID 조회

    Args:
        email: 사용자 이메일 주소

    Returns:
        Optional[str]: Account ID 또는 None (사용자를 찾지 못한 경우)

    Raises:
        Exception: API 호출 실패 시
    """
    try:
        jira = get_jira_client()
        users = jira.user_find_by_user_string(query=email)

        if users and len(users) > 0:
            account_id = users[0].get("accountId")
            return account_id
        else:
            logger.warning(f"No user found for email: {email}")
            return None

    except Exception as e:
        logger.error(f"Failed to search user by email {email}: {e}", exc_info=True)
        return None


def resolve_user_identifier(identifier: str) -> Optional[str]:
    """
    사용자 식별자(이메일 또는 accountId)를 accountId로 변환

    이메일 형식(@포함)이면 API로 accountId 조회
    이미 accountId 형식이면 그대로 반환

    Args:
        identifier: 이메일 주소 또는 Jira Account ID

    Returns:
        Optional[str]: Jira Account ID 또는 None

    Examples:
        >>> resolve_user_identifier("user@example.com")
        "5d5f9fbf2c6d3c0d8d5e8f9a"

        >>> resolve_user_identifier("5d5f9fbf2c6d3c0d8d5e8f9a")
        "5d5f9fbf2c6d3c0d8d5e8f9a"
    """
    if not identifier:
        return None

    identifier = identifier.strip()

    # 이미 accountId 형식이면 그대로 반환 (이메일이 아님)
    if "@" not in identifier:
        return identifier

    # 이메일이면 accountId로 변환
    return get_account_id_by_email(identifier)


def get_issue_url(issue_key: str) -> str:
    """
    Jira 이슈 URL 생성

    Args:
        issue_key: 이슈 키 (예: DCTC-1234)

    Returns:
        str: 이슈 URL
    """
    return f"{JIRA_URL}/browse/{issue_key}"


def get_custom_fields() -> List[Dict]:
    """
    Jira 프로젝트의 커스텀 필드 목록 조회

    Returns:
        List[Dict]: 커스텀 필드 목록
        [
            {
                "id": "customfield_10001",
                "name": "프로젝트",
                "custom": True,
                "schema": {"type": "string"}
            },
            ...
        ]

    Example:
        >>> fields = get_custom_fields()
        >>> project_field = next((f for f in fields if f['name'] == '프로젝트'), None)
        >>> if project_field:
        ...     print(f"Project field ID: {project_field['id']}")
    """
    try:
        jira = get_jira_client()
        fields = jira.get_all_fields()
        custom_fields = [f for f in fields if f.get("custom", False)]
        return custom_fields

    except Exception as e:
        logger.error(f"Failed to fetch custom fields: {e}", exc_info=True)
        return []


def format_custom_field_value(field_id: str, value: str, field_type: Optional[str] = None):
    """
    커스텀 필드 타입에 맞게 값을 포맷팅

    Args:
        field_id: 커스텀 필드 ID (예: customfield_10318)
        value: 설정할 값
        field_type: 필드 타입 (option, string, number, date 등) - 없으면 자동 감지 시도

    Returns:
        포맷팅된 값 (string, dict, list 등)

    Note:
        - string: 그대로 반환
        - option: {"value": "OP"} 형식
        - number: float로 변환
        - date: YYYY-MM-DD 형식 확인
        - array: 쉼표로 구분하여 리스트로 변환
    """
    if not value:
        return value

    # 필드 타입이 제공되지 않으면 자동 감지 시도
    if not field_type:
        try:
            custom_fields = get_custom_fields()
            field = next((f for f in custom_fields if f["id"] == field_id), None)
            if field:
                field_type = field.get("schema", {}).get("type")
        except Exception as e:
            logger.warning(f"Could not auto-detect field type for {field_id}: {e}")
            return value

    # 필드 타입에 따라 포맷팅
    if field_type == "option":
        # option 타입: {"value": "OP"}
        return {"value": value}
    elif field_type == "number":
        # number 타입: float로 변환
        try:
            return float(value)
        except (ValueError, TypeError):
            logger.warning(f"Could not convert {value} to number for {field_id}")
            return value
    elif field_type == "array":
        # array 타입: 쉼표로 구분하여 리스트로
        if isinstance(value, str):
            return [v.strip() for v in value.split(",")]
        return value
    else:
        # string, date, datetime 등은 그대로 반환
        return value
