from fastapi import APIRouter, Request
from starlette.responses import Response

from api.common.config.setting import get_config

router = APIRouter()


@router.get("/")
async def _get_index(request: Request):
    """
    ELB 상태 체크용 API
    """
    return Response(f"Madobi API - Environment: {get_config().ENVIRONMENT}")
