import gc
import os
import tracemalloc

import psutil

from api.common.util.logger import setup_logger

logger = setup_logger(__name__)


def get_memory_status() -> dict:
    """
    현재 프로세스의 상세 메모리 분석.

    tracemalloc을 사용하여 파일:라인별 메모리 할당량을 분석합니다.
    전체 라이브러리를 포함하여 분석합니다.

    Returns:
        dict: 상세 메모리 할당 정보
    """
    process = psutil.Process(os.getpid())
    memory_info = process.memory_info()

    # tracemalloc 확인
    if not tracemalloc.is_tracing():
        logger.warning("tracemalloc is not running. Start tracemalloc in lifespan to enable detailed analysis.")
        return {
            "summary": {
                "pid": os.getpid(),
                "memory_used_mb": round(memory_info.rss / 1024 / 1024, 2),
                "memory_percent": round(process.memory_percent(), 2),
                "total_objects": len(gc.get_objects()),
                "gc_status": "OK" if len(gc.garbage) == 0 else f"WARNING: {len(gc.garbage)} uncollectable objects",
            },
            "error": "tracemalloc is not running. Detailed analysis unavailable.",
            "top_allocations": [],
            "details": {},
        }

    # 스냅샷 찍기
    snapshot = tracemalloc.take_snapshot()
    tracemalloc_memory = tracemalloc.get_tracemalloc_memory()

    # 파일별 메모리 할당량 분석
    stats = snapshot.statistics("lineno")
    top_allocations = []

    for stat in stats:
        frame = stat.traceback[0]
        filename = frame.filename

        # frozen 모듈만 제외 (전체 라이브러리 포함)
        if filename.startswith("<"):
            continue

        # 경로 정리
        if "gen_ai/" in filename:
            display_path = filename.split("gen_ai/")[-1]
        elif "/code/" in filename:
            display_path = filename.split("/code/")[-1]
        elif "site-packages/" in filename:
            display_path = "site-packages/" + filename.split("site-packages/")[-1]
        else:
            display_path = filename

        top_allocations.append(
            {
                "file": display_path,
                "line": frame.lineno,
                "size_kb": round(stat.size / 1024, 2),
                "count": stat.count,
            }
        )

        if len(top_allocations) >= 30:
            break

    # GC 정보
    gc_count = gc.get_count()
    gc_stats = gc.get_stats()

    return {
        "summary": {
            "pid": os.getpid(),
            "memory_used_mb": round(memory_info.rss / 1024 / 1024, 2),
            "memory_percent": round(process.memory_percent(), 2),
            "total_objects": len(gc.get_objects()),
            "gc_status": "OK" if len(gc.garbage) == 0 else f"WARNING: {len(gc.garbage)} uncollectable objects",
        },
        "description": {
            "memory_used_mb": "실제 사용 중인 물리 메모리 (MB)",
            "memory_percent": "시스템 전체 메모리 대비 사용률 (%)",
            "total_objects": "Python 메모리에 존재하는 객체 수",
            "top_allocations": "파일:라인별 메모리 할당량 (size_kb: 메모리 KB, count: 객체 수)",
        },
        "top_allocations": top_allocations,
        "details": {
            "process": {
                "rss_mb": round(memory_info.rss / 1024 / 1024, 2),
                "vms_mb": round(memory_info.vms / 1024 / 1024, 2),
                "percent": round(process.memory_percent(), 2),
            },
            "gc": {
                "objects": len(gc.get_objects()),
                "garbage": len(gc.garbage),
                "collections": [stat["collections"] for stat in gc_stats],
                "thresholds": list(gc.get_threshold()),
            },
            "tracemalloc": {
                "is_tracing": True,
                "overhead_mb": round(tracemalloc_memory / 1024 / 1024, 2),
            },
        },
    }
