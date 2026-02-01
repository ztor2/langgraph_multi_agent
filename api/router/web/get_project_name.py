from fastapi import APIRouter

from api.common.config.constant import PROJECT_NAME_MAP

router = APIRouter()


@router.get("/names")
async def _get_proejct_names():
    return {"project_names": list(PROJECT_NAME_MAP.keys())}
