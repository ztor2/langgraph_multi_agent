import pandas as pd

from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.adcopy_generation.generator import (
    create_preset,
    delete_preset,
    generate_adcopy_workflow,
    get_adcopy_feedback,
    get_presets,
    update_preset,
)
from api.core.adcopy_generation.schema import AdcopyData, AdcopyDataResponse, AdcopyRequest, PresetListResponse

logger = setup_logger(__name__)


async def web_adcopy_generator(request: AdcopyRequest):
    """Generate advertising copies using the core generator."""
    try:
        return await generate_adcopy_workflow(request)
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during ad copy generation: {e}")


async def handle_get_adcopy_feedback(project: str) -> AdcopyDataResponse:
    """Handler: Get like/dislike adcopies for a project"""
    try:
        logger.info(f"Handler: Fetching adcopy feedback for project: '{project}'")
        feedback_data = await get_adcopy_feedback(project)

        like_copies = [
            AdcopyData(text=item["adcopy"], reason=item.get("reason")) for item in feedback_data["like_copies"]
        ]
        dislike_copies = [
            AdcopyData(text=item["adcopy"], reason=item.get("reason")) for item in feedback_data["dislike_copies"]
        ]

        logger.info(f"Handler: Returning {len(like_copies)} like copies and {len(dislike_copies)} dislike copies")
        return AdcopyDataResponse(like_copies=like_copies, dislike_copies=dislike_copies)
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during adcopy feedback retrieval: {e}")


async def handle_create_preset(project: str, name: str, content: str) -> dict:
    """Handle preset creation."""
    try:
        result = await create_preset(project, name, content)
        logger.info(f"Handler: Created preset '{name}' for project '{project}'")
        return result
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during preset creation: {e}")


async def handle_get_presets(project: str) -> PresetListResponse:
    """Handle getting presets for a project."""
    try:
        presets = await get_presets(project)
        logger.info(f"Handler: Retrieved {len(presets)} presets for project '{project}'")
        return PresetListResponse(presets=presets)
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during preset retrieval: {e}")


async def handle_update_preset(preset_id: int, name: str, content: str) -> dict:
    """Handle preset update."""
    try:
        result = await update_preset(preset_id, name, content)
        logger.info(f"Handler: Updated preset {preset_id}")
        return result
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during preset update: {e}")


async def handle_delete_preset(preset_id: int) -> dict:
    """Handle preset deletion."""
    try:
        await delete_preset(preset_id)
        logger.info(f"Handler: Deleted preset {preset_id}")
        return {"status": "success", "message": "프리셋이 삭제되었습니다."}
    except Exception as e:
        logger.exception(e)
        raise ServerError(f"Error occurred during preset deletion: {e}")
