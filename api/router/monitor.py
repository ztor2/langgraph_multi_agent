from fastapi import APIRouter, Query

from api.handler.monitor import get_memory_status

router = APIRouter()


@router.get("/memory")
async def _get_memory_status():
    """
    현재 프로세스의 상세 메모리 분석.

    파일:라인별 메모리 할당량을 분석합니다 (전체 라이브러리 포함).
    - summary: 기본 메모리 정보 (pid, 사용량, GC 상태)
    - top_allocations: 파일:라인별 메모리 할당량 상위 30개
    - details: 프로세스, GC, tracemalloc 상세 정보

    주의: tracemalloc으로 인해 5~10% 메모리 오버헤드가 발생합니다.
    """
    return get_memory_status()
