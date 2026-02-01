import hashlib
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import create_engine, text

from api.common.config.setting import get_db_adcopy_key
from api.common.error.exception import NotFoundError, ServerError
from api.common.util.logger import log_core, log_exception, setup_logger
from api.common.util.playwright import fetch_url_for_adcopy
from api.core.provider.chat import chat_completion

from .schema import AdcopyGenerationResponse, AdcopyRequest
from .util import validate_adcopy_length

logger = setup_logger(__name__)

# Jinja2 템플릿 환경 초기화
TEMPLATE_DIR = Path(__file__).parent / "templates"
jinja_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)


def get_db_info():
    return get_db_adcopy_key()


@log_exception(logger)
@log_core("adcopy_generation")
async def generate_adcopy_workflow(request: AdcopyRequest):
    """Generate advertising copies based on the request with length validation and retry."""
    logger.info(
        f"Generating {request.num_copies} copies for project: {request.project_name} using provider: {request.provider}"
    )

    try:
        # 상태 초기화
        status = "generating"
        warnings = []

        # 프롬프트 생성 및 LLM 호출
        logger.info(f"[Status: {status}] Generating initial prompt")
        prompt = await generate_adcopy_prompt(request)

        logger.info(f"[Status: {status}] Calling LLM for initial generation")
        generated_copies = await generate_adcopy(prompt, request.provider)

        logger.info(f"Initial generation completed: {len(generated_copies)} copies generated")

        # 길이 제한 검증 (length_limit 지정된 경우)
        if request.length_limit:
            status = "validating"
            logger.info(f"[Status: {status}] Validating length constraints")

            valid_copies = []
            failed_copies = []

            for item in generated_copies:
                validation_result = validate_adcopy_length(
                    item["adcopy"], request.length_limit, request.length_limit_type
                )

                if validation_result["valid"]:
                    valid_copies.append(item)
                else:
                    failed_copies.append(
                        {
                            "adcopy": item["adcopy"],
                            "strategy": item["strategy"],
                            "current_length": validation_result["current_length"],
                            "exceeded_by": validation_result["exceeded_by"],
                        }
                    )

            logger.info(
                f"Validation result: {len(valid_copies)} valid, {len(failed_copies)} failed (exceeded length limit)"
            )

            # 재시도 - 길이 제한 미준수 카피 발생 시
            if failed_copies:
                status = "retrying"
                logger.info(f"[Status: {status}] Retrying {len(failed_copies)} failed copies")

                # 재시도 프롬프트 생성
                retry_template = jinja_env.get_template("retry_length_limit.j2")
                retry_prompt = retry_template.render(
                    failed_copies=failed_copies,
                    num_copies=len(failed_copies),
                    length_limit=request.length_limit,
                    length_limit_type=request.length_limit_type,
                )

                # 재시도 LLM 호출
                logger.info(f"[Status: {status}] Calling LLM for retry generation")
                retry_copies = await generate_adcopy(retry_prompt, request.provider)

                logger.info(f"Retry generation completed: {len(retry_copies)} copies generated")

                # 재시도 결과 검증
                retry_valid_copies = []
                retry_failed_copies = []

                for item in retry_copies:
                    validation_result = validate_adcopy_length(
                        item["adcopy"], request.length_limit, request.length_limit_type
                    )

                    if validation_result["valid"]:
                        retry_valid_copies.append(item)
                    else:
                        retry_failed_copies.append(item)

                logger.info(
                    f"Retry validation result: {len(retry_valid_copies)} valid, {len(retry_failed_copies)} failed"
                )

                # 유효한 재시도 카피만 최종 결과에 추가
                valid_copies.extend(retry_valid_copies)

                # 재시도 후에도 실패한 카피가 있으면 제외하고 반환 후 경고 메시지 추가
                if retry_failed_copies:
                    total_failed = len(failed_copies)  # 초기 실패 개수
                    warnings.append(
                        f"{request.num_copies}개 중 {total_failed}개 카피가 길이 제한을 미준수하여 제외되었습니다."
                    )
                    logger.warning(f"{len(retry_failed_copies)} copies still failed after retry")

            # 최종 결과 설정
            final_copies = valid_copies

        else:
            # 길이 제한이 없는 경우 검증 스킵
            logger.info("Length limit not specified, skipping validation")
            final_copies = generated_copies

        # 최종 상태 결정
        if request.length_limit and len(final_copies) < request.num_copies:
            status = "partial_success"
        else:
            status = "completed"

        logger.info(
            f"[Status: {status}] Generation completed: {len(final_copies)} copies returned (requested: {request.num_copies})"
        )

        # 최종 응답 반환
        return AdcopyGenerationResponse(
            adcopies=final_copies, status=status, warnings=warnings if warnings else None
        ).model_dump()

    except Exception as e:
        logger.exception(f"Error generating copies: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def generate_adcopy_prompt(request: AdcopyRequest) -> str:
    """광고 카피 생성을 위한 프롬프트 생성"""
    logger.info(f"Generating prompt for project: {request.project_name}, use_feedback: {request.use_feedback}")

    # 템플릿 컨텍스트 초기화
    context = {
        "text_input": request.text_input,
        "num_copies": request.num_copies,
        "length_limit": request.length_limit,
        "length_limit_type": request.length_limit_type,
        "feedback_insights": None,
        "preset_content": None,
        "url_content": None,
    }

    # 피드백 처리
    if request.use_feedback:
        try:
            feedback_data = await get_adcopy_feedback(request.project_name)
            like_copies = feedback_data["like_copies"]
            dislike_copies = feedback_data["dislike_copies"]

            if not like_copies and not dislike_copies:
                raise ServerError(
                    f"'{request.project_name}' 프로젝트에 저장된 피드백 데이터가 없습니다. 피드백을 먼저 등록해주세요."
                )

            insights = await analyze_feedback_insights(like_copies, dislike_copies)
            if insights:
                context["feedback_insights"] = insights
                logger.info(f"Feedback insights added (length: {len(insights)})")
                logger.info(f"Feedback insights preview: {insights[:200]}")
        except ServerError:
            raise
        except Exception as e:
            logger.error(f"Error processing feedback: {str(e)}")
            raise ServerError(f"피드백 데이터 처리 중 오류가 발생했습니다: {str(e)}")

    # 프리셋 처리
    if request.preset_id:
        try:
            preset = await get_preset_by_id(request.preset_id)
            context["preset_content"] = preset["content"]
            logger.info(f"Preset added: '{preset['name']}'")
        except Exception as e:
            logger.error(f"Error fetching preset {request.preset_id}: {str(e)}")

    # URL 정보 처리
    if request.url_input:
        logger.info(f"URL crawling started: {request.url_input}")
        url_content = await fetch_url_for_adcopy(request.url_input)

        if not url_content or not url_content.strip():
            raise ServerError(f"입력한 URL의 정보를 찾을 수 없습니다: {request.url_input}")

        logger.info(f"URL crawled ({len(url_content)} chars). Preview: {url_content[:150]}")

        # LLM으로 핵심 정보만 추출
        template = jinja_env.get_template("url_extraction.j2")
        extraction_prompt = template.render(url_content=url_content)

        extracted_info = await chat_completion(
            user_message=extraction_prompt,
            provider="openai",
            model="gpt-4o",
        )

        if hasattr(extracted_info, "content"):
            refined_content = extracted_info.content
        elif isinstance(extracted_info, dict):
            refined_content = extracted_info.get("content", str(extracted_info))
        else:
            refined_content = str(extracted_info)

        logger.info(f"URL refined ({len(url_content)}->{len(refined_content)} chars). Content: {refined_content[:250]}")
        context["url_content"] = refined_content

    # 메인 프롬프트 템플릿 렌더링
    template = jinja_env.get_template("main_prompt.j2")
    prompt = template.render(**context)

    return prompt


async def generate_adcopy(prompt: str, provider: str) -> list:
    """프롬프트를 사용하여 광고 카피를 생성"""
    response = await chat_completion(
        user_message=prompt,
        provider=provider,
        structured_output=AdcopyGenerationResponse,
    )
    return response.get("adcopies", [])


@log_exception(logger)
@log_core("adcopy_generation")
async def update_adcopy_like(
    project: str, adcopy: str, reason: str = None, provider: str = None, prompt: str = None
) -> None:
    """Save a like adcopy to the database. Deletes existing dislike feedback if exists."""
    adcopy_hash = generate_adcopy_hash(adcopy)

    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            # 현재 피드백 수 확인
            count_query = text(
                """
                SELECT COUNT(*) FROM adcopy_feedback
                WHERE project = :project
            """
            )
            current_count = conn.execute(count_query, {"project": project}).scalar()

            # 기존 피드백이 있는지 확인
            check_existing_query = text(
                """
                SELECT COUNT(*) FROM adcopy_feedback
                WHERE project = :project
                  AND adcopy_hash = :adcopy_hash
            """
            )
            existing_count = conn.execute(
                check_existing_query, {"project": project, "adcopy_hash": adcopy_hash}
            ).scalar()

            # 새로운 피드백이고 이미 30개가 있다면 오류 발생
            if existing_count == 0 and current_count >= 30:
                logger.warning(f"Feedback limit reached for project: {project} ({current_count} feedbacks)")
                raise ServerError("FEEDBACK_LIMIT_EXCEEDED")

            # 먼저 반대 타입(dislike) 피드백 삭제
            delete_query = text(
                """
                DELETE FROM adcopy_feedback
                WHERE project = :project
                  AND adcopy_hash = :adcopy_hash
                  AND feedback_type = 'dislike'
            """
            )
            delete_result = conn.execute(delete_query, {"project": project, "adcopy_hash": adcopy_hash})
            if delete_result.rowcount > 0:
                logger.info(f"Deleted existing dislike feedback for adcopy in project: {project}")

            # 2. Like 피드백 저장 (Upsert)
            insert_query = text(
                """
                INSERT INTO adcopy_feedback
                (project, adcopy, adcopy_hash, feedback_type, reason, provider, prompt)
                VALUES (:project, :adcopy, :adcopy_hash, 'like', :reason, :provider, :prompt)
                ON CONFLICT (project, adcopy_hash, feedback_type)
                DO UPDATE SET
                    reason = EXCLUDED.reason,
                    updated_at = NOW(),
                    provider = COALESCE(EXCLUDED.provider, adcopy_feedback.provider),
                    prompt = COALESCE(EXCLUDED.prompt, adcopy_feedback.prompt)
            """
            )

            conn.execute(
                insert_query,
                {
                    "project": project,
                    "adcopy": adcopy,
                    "adcopy_hash": adcopy_hash,
                    "reason": reason,
                    "provider": provider,
                    "prompt": prompt,
                },
            )
            conn.commit()
            logger.info(f"Successfully saved like adcopy for project: {project}")
    except Exception as e:
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def update_adcopy_dislike(
    project: str, adcopy: str, reason: str = None, provider: str = None, prompt: str = None
) -> None:
    """Save a dislike adcopy with optional reason to the database. Deletes existing like feedback if exists."""
    adcopy_hash = generate_adcopy_hash(adcopy)

    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            # 0. 현재 피드백 개수 확인 (최대 30개 제한)
            count_query = text(
                """
                SELECT COUNT(*) FROM adcopy_feedback
                WHERE project = :project
            """
            )
            current_count = conn.execute(count_query, {"project": project}).scalar()

            # 기존 피드백이 있는지 확인
            check_existing_query = text(
                """
                SELECT COUNT(*) FROM adcopy_feedback
                WHERE project = :project
                  AND adcopy_hash = :adcopy_hash
            """
            )
            existing_count = conn.execute(
                check_existing_query, {"project": project, "adcopy_hash": adcopy_hash}
            ).scalar()

            # 새로운 피드백이고 이미 30개가 있다면 오류
            if existing_count == 0 and current_count >= 30:
                logger.warning(f"Feedback limit reached for project: {project} ({current_count} feedbacks)")
                raise ServerError("FEEDBACK_LIMIT_EXCEEDED")

            # 1. 먼저 반대 타입(like) 피드백 삭제
            delete_query = text(
                """
                DELETE FROM adcopy_feedback
                WHERE project = :project
                  AND adcopy_hash = :adcopy_hash
                  AND feedback_type = 'like'
            """
            )
            delete_result = conn.execute(delete_query, {"project": project, "adcopy_hash": adcopy_hash})
            if delete_result.rowcount > 0:
                logger.info(f"Deleted existing like feedback for adcopy in project: {project}")

            # 2. Dislike 피드백 저장 (Upsert)
            insert_query = text(
                """
                INSERT INTO adcopy_feedback
                (project, adcopy, adcopy_hash, feedback_type, reason, provider, prompt)
                VALUES (:project, :adcopy, :adcopy_hash, 'dislike', :reason, :provider, :prompt)
                ON CONFLICT (project, adcopy_hash, feedback_type)
                DO UPDATE SET
                    reason = EXCLUDED.reason,
                    updated_at = NOW(),
                    provider = COALESCE(EXCLUDED.provider, adcopy_feedback.provider),
                    prompt = COALESCE(EXCLUDED.prompt, adcopy_feedback.prompt)
            """
            )

            conn.execute(
                insert_query,
                {
                    "project": project,
                    "adcopy": adcopy,
                    "adcopy_hash": adcopy_hash,
                    "reason": reason,
                    "provider": provider,
                    "prompt": prompt,
                },
            )
            conn.commit()
            logger.info(f"Successfully saved dislike adcopy for project: {project}")
    except Exception as e:
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def delete_adcopy(project: str, adcopy: str) -> None:
    """Delete an adcopy (both like and dislike) from the database."""
    adcopy_hash = generate_adcopy_hash(adcopy)

    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            # 해시 기반 삭제
            query = text(
                """
                DELETE FROM adcopy_feedback
                WHERE project = :project
                  AND adcopy_hash = :adcopy_hash
            """
            )

            result = conn.execute(query, {"project": project, "adcopy_hash": adcopy_hash})
            conn.commit()

            if result.rowcount == 0:
                raise NotFoundError("Adcopy feedback not found.")

            logger.info(f"Successfully deleted adcopy for project: {project} (deleted {result.rowcount} record(s))")
    except Exception as e:
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def delete_all_adcopy_feedback(project: str) -> int:
    """Delete all adcopy feedbacks for a project."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                DELETE FROM adcopy_feedback
                WHERE project = :project
            """
            )

            result = conn.execute(query, {"project": project})
            conn.commit()

            deleted_count = result.rowcount
            logger.info(f"Successfully deleted all feedback for project: {project} (deleted {deleted_count} record(s))")
            return deleted_count
    except Exception as e:
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def get_adcopy_feedback(project: str):
    """Get both like and dislike adcopies for a project from database.

    Returns:
        dict: {"like_copies": List[dict], "dislike_copies": List[dict]}
              Each item has "adcopy" and optional "reason"
    """
    try:
        logger.info(f"Fetching adcopy feedback for project: '{project}'")

        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            # Like 카피 조회
            like_result = conn.execute(
                text(
                    """
                    SELECT adcopy, reason
                    FROM adcopy_feedback
                    WHERE project = :project AND feedback_type = 'like'
                    ORDER BY created_at DESC
                """
                ),
                {"project": project},
            )
            like_rows = like_result.fetchall()
            like_copies = [{"adcopy": row[0], "reason": row[1]} for row in like_rows]
            logger.info(f"Found {len(like_copies)} like copies for project '{project}'")

            # Dislike 카피 조회
            dislike_result = conn.execute(
                text(
                    """
                    SELECT adcopy, reason
                    FROM adcopy_feedback
                    WHERE project = :project AND feedback_type = 'dislike'
                    ORDER BY created_at DESC
                """
                ),
                {"project": project},
            )
            dislike_rows = dislike_result.fetchall()
            dislike_copies = [{"adcopy": row[0], "reason": row[1]} for row in dislike_rows]
            logger.info(f"Found {len(dislike_copies)} dislike copies for project '{project}'")

        return {"like_copies": like_copies, "dislike_copies": dislike_copies}
    except Exception as e:
        logger.exception(f"Error getting feedback data: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def analyze_feedback_insights(like_copies: list, dislike_copies: list) -> str:
    """피드백 데이터를 LLM으로 분석하여 카피 생성 가이드 도출"""
    logger.info(f"Analyzing {len(like_copies)} like and {len(dislike_copies)} dislike copies")

    if not like_copies and not dislike_copies:
        logger.warning("No feedback data to analyze")
        return ""

    # 템플릿을 사용한 분석 프롬프트 생성
    template = jinja_env.get_template("feedback_analysis.j2")
    analysis_prompt = template.render(like_copies=like_copies, dislike_copies=dislike_copies)

    try:
        logger.info("Calling LLM for feedback analysis")
        response = await chat_completion(
            user_message=analysis_prompt,
            provider="openai",
            model="gpt-4o-mini",
        )

        insights = response.get("content", "")
        logger.info(f"Generated feedback insights (length: {len(insights)})")
        logger.info(f"Insights preview: {insights[:200]}...")

        return insights
    except Exception as e:
        logger.exception(f"Error analyzing feedback insights: {str(e)}")
        fallback = ""
        if like_copies:
            fallback += "\n좋았던 카피들:\n" + "\n".join([f"- {c['adcopy']}" for c in like_copies[:5]])
        if dislike_copies:
            fallback += "\n\n나쁜 카피들:\n" + "\n".join([f"- {c['adcopy']}" for c in dislike_copies[:5]])
        return fallback


@log_exception(logger)
@log_core("adcopy_generation")
async def get_customer_list() -> list[str]:
    """Get customer list from the database."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{name}", pool_pre_ping=True)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT DISTINCT campaign FROM copywriting_history"))
            campaign_list = [row[0] for row in result.fetchall()]

        return campaign_list
    except Exception as e:
        raise ServerError(e)


def generate_adcopy_hash(adcopy: str) -> str:
    """광고카피 저장을 위한 MD5 hash 생성(검색 속도 향상 및 중복 방지)"""
    return hashlib.md5(adcopy.encode("utf-8")).hexdigest()


@log_exception(logger)
@log_core("adcopy_generation")
async def create_preset(project: str, name: str, content: str) -> dict:
    """Create a new adcopy preset."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        db_name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db_name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                INSERT INTO adcopy_preset (project, name, content)
                VALUES (:project, :name, :content)
                RETURNING id, project, name, content, created_at, updated_at
            """
            )

            result = conn.execute(query, {"project": project, "name": name, "content": content})
            conn.commit()

            row = result.fetchone()
            logger.info(f"Successfully created preset '{name}' for project: {project}")

            return {
                "id": row[0],
                "project": row[1],
                "name": row[2],
                "content": row[3],
                "created_at": row[4].isoformat() if row[4] else None,
                "updated_at": row[5].isoformat() if row[5] else None,
            }
    except Exception as e:
        logger.exception(f"Error creating preset: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def get_presets(project: str) -> list:
    """Get all presets for a project."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        db_name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db_name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                SELECT id, project, name, content, created_at, updated_at
                FROM adcopy_preset
                WHERE project = :project
                ORDER BY created_at DESC
            """
            )

            result = conn.execute(query, {"project": project})
            rows = result.fetchall()

            presets = []
            for row in rows:
                presets.append(
                    {
                        "id": row[0],
                        "project": row[1],
                        "name": row[2],
                        "content": row[3],
                        "created_at": row[4].isoformat() if row[4] else None,
                        "updated_at": row[5].isoformat() if row[5] else None,
                    }
                )

            logger.info(f"Found {len(presets)} presets for project: {project}")
            return presets
    except Exception as e:
        logger.exception(f"Error getting presets: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def get_preset_by_id(preset_id: int) -> dict:
    """Get a specific preset by ID."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        db_name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db_name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                SELECT id, project, name, content, created_at, updated_at
                FROM adcopy_preset
                WHERE id = :preset_id
            """
            )

            result = conn.execute(query, {"preset_id": preset_id})
            row = result.fetchone()

            if not row:
                raise NotFoundError(f"Preset with id {preset_id} not found")

            return {
                "id": row[0],
                "project": row[1],
                "name": row[2],
                "content": row[3],
                "created_at": row[4].isoformat() if row[4] else None,
                "updated_at": row[5].isoformat() if row[5] else None,
            }
    except Exception as e:
        logger.exception(f"Error getting preset by id: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def update_preset(preset_id: int, name: str, content: str) -> dict:
    """Update an existing preset."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        db_name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db_name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                UPDATE adcopy_preset
                SET name = :name, content = :content, updated_at = NOW()
                WHERE id = :preset_id
                RETURNING id, project, name, content, created_at, updated_at
            """
            )

            result = conn.execute(query, {"preset_id": preset_id, "name": name, "content": content})
            conn.commit()

            row = result.fetchone()
            if not row:
                raise NotFoundError(f"Preset with id {preset_id} not found")

            logger.info(f"Successfully updated preset {preset_id}")

            return {
                "id": row[0],
                "project": row[1],
                "name": row[2],
                "content": row[3],
                "created_at": row[4].isoformat() if row[4] else None,
                "updated_at": row[5].isoformat() if row[5] else None,
            }
    except Exception as e:
        logger.exception(f"Error updating preset: {str(e)}")
        raise ServerError(e)


@log_exception(logger)
@log_core("adcopy_generation")
async def delete_preset(preset_id: int) -> None:
    """Delete a preset."""
    try:
        db = get_db_info()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        db_name = db["DB_NAME"]

        engine = create_engine(f"postgresql://{user}:{password}@{host}:{port}/{db_name}", pool_pre_ping=True)
        with engine.connect() as conn:
            query = text(
                """
                DELETE FROM adcopy_preset
                WHERE id = :preset_id
            """
            )

            result = conn.execute(query, {"preset_id": preset_id})
            conn.commit()

            if result.rowcount == 0:
                raise NotFoundError(f"Preset with id {preset_id} not found")

            logger.info(f"Successfully deleted preset {preset_id}")
    except Exception as e:
        logger.exception(f"Error deleting preset: {str(e)}")
        raise ServerError(e)
