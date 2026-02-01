from fastapi import APIRouter, Body, Request

from api.common.error.exception import ServerError
from api.core.adcopy_generation.generator import (
    delete_adcopy,
    delete_all_adcopy_feedback,
    update_adcopy_dislike,
    update_adcopy_like,
)
from api.core.adcopy_generation.schema import (
    AdcopyDataResponse,
    AdcopyDeleteModel,
    AdcopyDislikeModel,
    AdcopyLikeModel,
    AdcopyRequest,
    CreatePresetRequest,
    DeleteAllFeedbackModel,
    DeletePresetRequest,
    PresetListResponse,
    UpdatePresetRequest,
)
from api.handler.web.adcopy_generation import (
    handle_create_preset,
    handle_delete_preset,
    handle_get_adcopy_feedback,
    handle_get_presets,
    handle_update_preset,
    web_adcopy_generator,
)

router = APIRouter()


@router.post("/generate_adcopy")
async def _post_generate_adcopy(request: AdcopyRequest):
    """Generate advertising copies."""
    return await web_adcopy_generator(request)


@router.post("/generate_adcopy_dev_test")
async def _post_generate_adcopy_test(request: AdcopyRequest):
    """Test endpoint"""
    # 테스트용 더미 응답 생성
    num_copies = request.num_copies or 5
    length_limit = request.length_limit or 50

    # 성공 카피
    success_copies = [
        {"adcopy": "신세계쇼핑 특가 세일", "strategy": "간결한 메시지 전달"},
        {"adcopy": "오늘만 최대 50% 할인", "strategy": "긴급성 강조"},
        {"adcopy": "프리미엄 브랜드 대전", "strategy": "브랜드 가치 부각"},
    ]

    # 실패 카피
    failed_copies = [
        {
            "adcopy": "신세계쇼핑에서 진행하는 특별 기획전! 프리미엄 브랜드부터 생활용품까지 모두 최대 50% 할인!",
            "strategy": "상세 정보 제공",
        },
        {
            "adcopy": "지금 바로 신세계쇼핑 앱에서 확인하세요. 다양한 혜택과 함께 특별한 쇼핑 경험을 제공합니다.",
            "strategy": "행동 유도 + 가치 제안",
        },
    ]

    # 성공/실패 카피 수 계산
    success_count = min(3, num_copies)
    failed_count = max(0, num_copies - success_count)

    # 반환할 성공 카피
    returned_copies = success_copies[:success_count]

    # 경고 메시지
    warnings = []
    if failed_count > 0:
        warnings = [f"{num_copies}개 중 {failed_count}개 카피가 길이 제한을 미준수하여 제외되었습니다."]
        status = "partial_success"
    else:
        status = "completed"

    return {"adcopies": returned_copies, "status": status, "warnings": warnings if warnings else None}


@router.post("/update_adcopy_like", response_description="save like adcopy", response_model=dict)
async def _post_update_adcopy_like(request: Request, adcopy_like: AdcopyLikeModel = Body(...)):
    """Save a like adcopy to database."""
    try:
        await update_adcopy_like(
            adcopy_like.project, adcopy_like.adcopy, adcopy_like.reason, adcopy_like.provider, adcopy_like.prompt
        )
    except Exception as e:
        return {"error": str(e)}

    return {"status": "success"}


@router.post("/update_adcopy_dislike", response_description="save dislike adcopy", response_model=dict)
async def _post_update_adcopy_dislike(request: Request, adcopy_dislike: AdcopyDislikeModel = Body(...)):
    """Save a dislike adcopy with reason to database."""
    try:
        await update_adcopy_dislike(
            adcopy_dislike.project,
            adcopy_dislike.adcopy,
            adcopy_dislike.reason,
            adcopy_dislike.provider,
            adcopy_dislike.prompt,
        )
    except Exception as e:
        return {"error": str(e)}

    return {"status": "success"}


@router.get("/get_adcopy_feedback", response_model=AdcopyDataResponse)
async def _get_adcopy_feedback(request: Request, project: str):
    """Get all adcopies for a project."""
    return await handle_get_adcopy_feedback(project)


@router.delete("/delete_adcopy", response_model=dict)
async def _delete_adcopy(request: Request, delete_data: AdcopyDeleteModel = Body(...)):
    """Delete an adcopy from database"""
    try:
        await delete_adcopy(delete_data.project, delete_data.adcopy)
        return {"status": "success", "message": "삭제되었습니다."}
    except Exception as e:
        raise ServerError(e)


@router.delete("/delete_all_feedback", response_model=dict)
async def _delete_all_feedback(request: Request, delete_data: DeleteAllFeedbackModel = Body(...)):
    """Delete all feedback for a project"""
    try:
        deleted_count = await delete_all_adcopy_feedback(delete_data.project)
        return {
            "status": "success",
            "message": f"{deleted_count}개의 피드백이 삭제되었습니다.",
            "deleted_count": deleted_count,
        }
    except Exception as e:
        raise ServerError(e)


# ===================================================================
# Preset Management Endpoints
# ===================================================================


@router.post("/create_preset", response_model=dict, response_description="Create a new preset")
async def _post_create_preset(request: Request, preset_request: CreatePresetRequest = Body(...)):
    """Create a new adcopy preset."""
    try:
        result = await handle_create_preset(preset_request.project, preset_request.name, preset_request.content)
        return result
    except Exception as e:
        raise ServerError(e)


@router.get("/get_presets", response_model=PresetListResponse, response_description="Get all presets for a project")
async def _get_presets(request: Request, project: str):
    """Get all presets for a project."""
    try:
        return await handle_get_presets(project)
    except Exception as e:
        raise ServerError(e)


@router.put("/update_preset", response_model=dict, response_description="Update a preset")
async def _put_update_preset(request: Request, preset_request: UpdatePresetRequest = Body(...)):
    """Update an existing preset."""
    try:
        result = await handle_update_preset(preset_request.id, preset_request.name, preset_request.content)
        return result
    except Exception as e:
        raise ServerError(e)


@router.delete("/delete_preset", response_model=dict, response_description="Delete a preset")
async def _delete_preset(request: Request, preset_request: DeletePresetRequest = Body(...)):
    """Delete a preset."""
    try:
        result = await handle_delete_preset(preset_request.id)
        return result
    except Exception as e:
        raise ServerError(e)
