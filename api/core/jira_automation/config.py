"""
Jira Automation Configuration

Google Sheets 기반 설정 로드 및 캐싱 관리
"""

import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from api.common.util.logger import log_core, setup_logger
from api.common.util.spreadsheet import read_worksheet
from api.core.jira_automation.schema import ConfigValidationError, FormField, StoryType, TeamReporterMapping

logger = setup_logger(__name__)


class JiraAutomationConfig:
    """
    지라 자동화 설정 관리

    Google Sheets에서 설정을 읽어와 메모리에 캐싱
    - 캐시 TTL: 30분
    - Warm-up: 서버 시작 시 자동 로드
    - 스케줄러: 25분마다 자동 갱신

    Usage:
        # Google Sheets Key 설정 (하드코딩 또는 동적 설정)
        JiraAutomationConfig.GOOGLE_SHEET_KEY = "YOUR_SHEET_KEY_HERE"

        # 설정 로드
        story_types = JiraAutomationConfig.get_story_types()
    """

    # Google Sheets Key (하드코딩 또는 외부에서 설정)
    GOOGLE_SHEET_KEY: str = "1LfARW-96-m78ouMTcpxwNg0FYLPTXroDDw5oPKtEG-E"  # TODO: 실제 시트 키로 변경

    # 캐시
    _cache: Optional[Dict] = None
    _cache_time: Optional[datetime] = None
    _cache_ttl = timedelta(minutes=30)

    @classmethod
    def _is_cache_expired(cls) -> bool:
        """캐시 만료 여부 확인"""
        if cls._cache_time is None:
            return True
        return datetime.now() - cls._cache_time > cls._cache_ttl

    @classmethod
    def get_story_types(cls, force_refresh: bool = False) -> List[StoryType]:
        """
        스토리 타입 목록 가져오기 (캐싱)

        Args:
            force_refresh: 강제 갱신 여부

        Returns:
            List[StoryType]: 스토리 타입 목록
        """
        if force_refresh or cls._is_cache_expired() or cls._cache is None:
            cls._load_all_config()
        return cls._cache["story_types"]

    @classmethod
    def get_categories(cls) -> List[str]:
        """
        스토리 카테고리 목록 가져오기

        Returns:
            List[str]: 카테고리 목록 (중복 제거됨)
        """
        story_types = cls.get_story_types()
        categories = list(set(st.story_category for st in story_types))
        return sorted(categories)

    @classmethod
    def get_categories_grouped(cls) -> Dict[str, List[str]]:
        """
        main_category로 그룹핑된 카테고리 목록 가져오기

        Returns:
            Dict[str, List[str]]: {main_category: [story_category, ...]} 형태
        """
        story_types = cls.get_story_types()
        grouped: Dict[str, List[str]] = {}

        for st in story_types:
            main_cat = st.main_category
            if main_cat not in grouped:
                grouped[main_cat] = []
            if st.story_category not in grouped[main_cat]:
                grouped[main_cat].append(st.story_category)

        # 각 그룹 내 카테고리 정렬
        for main_cat in grouped:
            grouped[main_cat] = sorted(grouped[main_cat])

        return grouped

    @classmethod
    def get_stories_by_category(cls, category: str) -> List[StoryType]:
        """
        특정 카테고리의 스토리 목록 가져오기

        Args:
            category: 카테고리 이름

        Returns:
            List[StoryType]: 스토리 타입 목록
        """
        story_types = cls.get_story_types()
        return [st for st in story_types if st.story_category == category]

    @classmethod
    def get_story_by_name(cls, story_name: str) -> Optional[StoryType]:
        """
        스토리 이름으로 스토리 타입 가져오기

        Args:
            story_name: 스토리 이름 (예: 자동입찰솔루션)

        Returns:
            Optional[StoryType]: 스토리 타입 (없으면 None)
        """
        story_types = cls.get_story_types()
        for st in story_types:
            if st.story_name == story_name:
                return st
        return None

    @classmethod
    def get_form_fields(cls, story_name: str) -> List[FormField]:
        """
        특정 스토리의 폼 필드 가져오기 (정렬됨)

        Args:
            story_name: 스토리 이름

        Returns:
            List[FormField]: 활성화된 폼 필드 목록 (field_order로 정렬)
        """
        if cls._is_cache_expired() or cls._cache is None:
            cls._load_all_config()

        # active=True인 필드만 필터링
        fields = [field for field in cls._cache["form_fields"] if field.story_name == story_name and field.active]
        fields.sort(key=lambda x: x.field_order)
        return fields

    @classmethod
    def get_team_reporter_mappings(cls) -> List[TeamReporterMapping]:
        """
        팀 → 지라 보고자 매핑 목록 가져오기

        Returns:
            List[TeamReporterMapping]: 매핑 목록
        """
        if cls._is_cache_expired() or cls._cache is None:
            cls._load_all_config()
        return cls._cache["team_reporter_mappings"]

    @classmethod
    def get_reporter_by_team(cls, team_name: str) -> Optional[TeamReporterMapping]:
        """
        팀명으로 지라 보고자 정보 가져오기

        Args:
            team_name: 팀 이름 (예: 마케팅팀)

        Returns:
            Optional[TeamReporterMapping]: 매핑 정보 (없으면 None)
        """
        mappings = cls.get_team_reporter_mappings()
        for mapping in mappings:
            if mapping.team_name == team_name:
                return mapping
        return None

    @classmethod
    @log_core("jira_automation")
    def _load_all_config(cls):
        """
        Google Sheets에서 전체 설정 로드

        시트 3개를 읽어서 Pydantic 모델로 변환 후 캐싱
        """
        start_time = time.time()

        try:
            # Google Sheets Key 확인
            if not cls.GOOGLE_SHEET_KEY:
                raise ValueError(
                    "Google Sheets Key가 설정되지 않았습니다. " "JiraAutomationConfig.GOOGLE_SHEET_KEY를 설정해주세요."
                )

            sheet_key = cls.GOOGLE_SHEET_KEY

            # 3개 시트 읽기
            logger.debug("Reading story_types sheet...")
            story_types_data = read_worksheet(sheet_key, "story_types", as_dict=True)

            logger.debug("Reading form_fields sheet...")
            form_fields_data = read_worksheet(sheet_key, "form_fields", as_dict=True)

            logger.debug("Reading team_reporter_mapping sheet...")
            team_reporter_data = read_worksheet(sheet_key, "team_reporter_mapping", as_dict=True)

            # Pydantic 모델로 변환
            story_types = []
            for row in story_types_data:
                # 빈 행 스킵
                if not row.get("story_name"):
                    continue
                story_types.append(StoryType(**row))

            form_fields = []
            for row in form_fields_data:
                # 빈 행 스킵
                if not row.get("story_name"):
                    continue
                # required, active 필드 boolean 변환
                if "required" in row:
                    row["required"] = str(row["required"]).upper() in ["TRUE", "1", "YES"]
                if "active" in row:
                    row["active"] = str(row["active"]).upper() in ["TRUE", "1", "YES"]
                # placeholder, field_describtion이 숫자인 경우 문자열로 변환
                if "placeholder" in row and row["placeholder"] is not None:
                    row["placeholder"] = str(row["placeholder"])
                if "field_describtion" in row and row["field_describtion"] is not None:
                    row["field_describtion"] = str(row["field_describtion"])
                form_fields.append(FormField(**row))

            team_mappings = []
            for row in team_reporter_data:
                # 빈 행 스킵
                if not row.get("team_name"):
                    continue
                team_mappings.append(TeamReporterMapping(**row))

            # 캐시 업데이트
            cls._cache = {
                "story_types": story_types,
                "form_fields": form_fields,
                "team_reporter_mappings": team_mappings,
            }
            cls._cache_time = datetime.now()

            elapsed = time.time() - start_time
            logger.info(
                f"Config loaded successfully in {elapsed:.3f}s - "
                f"{len(story_types)} story types, "
                f"{len(form_fields)} form fields, "
                f"{len(team_mappings)} team mappings"
            )

        except Exception as e:
            logger.error(f"Failed to load config from Google Sheets: {e}", exc_info=True)
            raise

    @classmethod
    def refresh_cache(cls):
        """
        스케줄러가 호출하는 캐시 갱신 함수

        백그라운드에서 주기적으로 호출되어 캐시를 갱신
        """
        logger.info("Scheduled cache refresh triggered")
        try:
            cls._load_all_config()
            logger.info("Cache refreshed successfully")
        except Exception as e:
            logger.error(f"Failed to refresh cache: {e}")

    @classmethod
    @log_core("jira_automation")
    def validate_config(cls) -> List[ConfigValidationError]:
        """
        설정 유효성 검사

        Returns:
            List[ConfigValidationError]: 발견된 오류 목록 (빈 리스트면 정상)
        """
        errors = []

        try:
            story_types = cls.get_story_types()
            form_fields = cls._cache["form_fields"]
            team_mappings = cls.get_team_reporter_mappings()

            # 1. story_name 중복 체크
            story_names = [st.story_name for st in story_types]
            if len(story_names) != len(set(story_names)):
                duplicates = [sn for sn in story_names if story_names.count(sn) > 1]
                errors.append(
                    ConfigValidationError(
                        error_type="duplicate",
                        message=f"중복된 story_name 발견: {', '.join(set(duplicates))}",
                        location="story_types 시트",
                    )
                )

            # 2. form_fields의 story_name 참조 검증
            story_name_set = set(story_names)
            for field in form_fields:
                if field.story_name not in story_name_set:
                    errors.append(
                        ConfigValidationError(
                            error_type="missing_reference",
                            message=f"존재하지 않는 story_name 참조: {field.story_name}",
                            location=f"form_fields 시트, field_name={field.field_name}",
                        )
                    )

            # 3. select 타입 필드의 options 필수 체크
            for field in form_fields:
                if field.field_type == "select" and not field.options:
                    errors.append(
                        ConfigValidationError(
                            error_type="missing_required",
                            message=f"select 타입인데 options가 없음",
                            location=f"form_fields 시트, {field.story_name}.{field.field_name}",
                        )
                    )

            # 4. team_name 중복 체크
            team_names = [tm.team_name for tm in team_mappings]
            if len(team_names) != len(set(team_names)):
                duplicates = [name for name in team_names if team_names.count(name) > 1]
                errors.append(
                    ConfigValidationError(
                        error_type="duplicate",
                        message=f"중복된 team_name 발견: {', '.join(set(duplicates))}",
                        location="team_reporter_mapping 시트",
                    )
                )

            # 5. 각 story에 최소 1개 이상의 필드 존재 확인
            for st in story_types:
                field_count = len([f for f in form_fields if f.story_name == st.story_name])
                if field_count == 0:
                    errors.append(
                        ConfigValidationError(
                            error_type="missing_required",
                            message=f"폼 필드가 정의되지 않음",
                            location=f"story_name={st.story_name}",
                        )
                    )

            if not errors:
                logger.info("Config validation passed")
            else:
                logger.warning(f"Config validation found {len(errors)} errors")

        except Exception as e:
            logger.error(f"Config validation failed: {e}")
            errors.append(
                ConfigValidationError(
                    error_type="invalid_field", message=f"검증 중 오류 발생: {str(e)}", location="전체"
                )
            )

        return errors

    @classmethod
    def get_cache_info(cls) -> Dict:
        """
        캐시 상태 정보 반환 (디버깅/모니터링용)

        Returns:
            Dict: 캐시 정보
        """
        return {
            "is_cached": cls._cache is not None,
            "is_expired": cls._is_cache_expired(),
            "cache_time": cls._cache_time.strftime("%Y-%m-%d %H:%M:%S") if cls._cache_time else None,
            "cache_ttl_minutes": cls._cache_ttl.total_seconds() / 60,
            "story_types_count": len(cls._cache["story_types"]) if cls._cache else 0,
            "form_fields_count": len(cls._cache["form_fields"]) if cls._cache else 0,
            "team_mappings_count": len(cls._cache["team_reporter_mappings"]) if cls._cache else 0,
        }
