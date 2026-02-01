import asyncio
import json
from contextlib import asynccontextmanager

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool
from sqlmodel import Session, SQLModel, create_engine

from api.common.config.setting import get_db_common_key
from api.common.util.logger import setup_logger
from api.database.model import ApiLog, ErrorLog, SystemLog

logger = setup_logger(__name__)

db_user = get_db_common_key()["DB_USER"]
db_password = get_db_common_key()["DB_PASSWORD"]
db_host = get_db_common_key()["DB_HOST"]
db_port = get_db_common_key()["DB_PORT"]
db_name = get_db_common_key()["DB_NAME"]

DATABASE_URL = f"postgresql+psycopg2://{db_user}:{db_password}" f"@{db_host}:{db_port}/{db_name}"

engine = create_engine(
    DATABASE_URL,
    echo=False,  # 운영에서는 쿼리 로그를 남기지 않음 (필요시만 True)
    pool_size=10,  # 동시에 유지할 커넥션 수 (트래픽/DB 성능에 따라 5~20 추천)
    max_overflow=20,  # 임시로 추가 생성 가능한 커넥션 수 (pool_size의 2배 정도)
    pool_recycle=1800,  # 커넥션 재활용 주기(초) - 30분(1800초) 권장
    pool_timeout=30,  # 커넥션 풀에서 커넥션을 얻을 때 최대 대기 시간(초)
)


def get_session():
    with Session(engine) as session:
        yield session


class LangGraphCheckpointerPool:
    _pool = None
    _lock = asyncio.Lock()

    @classmethod
    async def get_pool(cls):
        if cls._pool is not None:
            return cls._pool
        async with cls._lock:
            if cls._pool is not None:
                return cls._pool
            db = get_db_common_key()
            conninfo = (
                f"postgresql://{db['DB_USER']}:{db['DB_PASSWORD']}" f"@{db['DB_HOST']}:{db['DB_PORT']}/{db['DB_NAME']}"
            )
            logger.info(f"비동기 체크포인트 풀 생성: {db['DB_HOST']}:{db['DB_PORT']}/{db['DB_NAME']}")
            cls._pool = AsyncConnectionPool(
                conninfo=conninfo,
                min_size=1,
                max_size=20,
                timeout=30,
            )
            # 연결 풀을 명시적으로 열기
            await cls._pool.open()
            logger.info("비동기 체크포인트 풀 생성 완료")
            return cls._pool

    @classmethod
    @asynccontextmanager
    async def get_checkpointer(cls, create_table: bool = False):
        logger.info("get_checkpointer() called")
        pool = await cls.get_pool()

        try:
            logger.info("비동기 체크포인트 생성 시도")
            async with pool.connection() as conn:
                logger.info("데이터베이스 연결 성공")
                checkpointer = AsyncPostgresSaver(conn)

                if create_table:
                    try:
                        await conn.set_autocommit(True)
                        await checkpointer.setup()
                        logger.info("비동기 체크포인트 설정 완료")
                        yield checkpointer
                    except Exception as setup_error:
                        logger.error(f"비동기 체크포인트 설정 실패: {setup_error}")
                        raise
                else:
                    yield checkpointer
        except Exception as e:
            logger.error(f"비동기 체크포인트 생성 실패: {e}")
            raise


def add_api_log(
    domain: str,
    run_time: float,
    status_code: int,
    user_agent: str = None,
    request_id: str = None,
    method: str = None,
    req_url: str = None,
    req_param: str = None,
    req_body: str = None,
    res_body: str = None,
):
    """
    API 요청/응답 로그를 저장하는 함수
    """
    # 한글 인코딩 처리
    if req_param:
        try:
            req_param = json.dumps(json.loads(req_param), ensure_ascii=False)
        except:
            pass

    if req_body:
        try:
            if isinstance(req_body, str):
                req_body = json.dumps(json.loads(req_body), ensure_ascii=False)
        except:
            pass

    if res_body:
        try:
            if isinstance(res_body, str):
                res_body = json.dumps(json.loads(res_body), ensure_ascii=False)
        except:
            pass

    # run_time을 소수점 3자리까지만 저장
    run_time = round(run_time, 3)

    with Session(engine) as session:
        log = ApiLog(
            domain=domain,
            run_time=run_time,
            status_code=status_code,
            user_agent=user_agent,
            request_id=request_id,
            method=method,
            req_url=req_url,
            req_param=req_param[:256] if req_param else None,
            req_body=req_body[:4096] if req_body else None,
            res_body=res_body[:4096] if res_body else None,
        )
        session.add(log)
        session.commit()


def add_error_log(
    message: str,
    error_type: str = None,
    status_code: int = None,
    stack_trace: str = None,
    module: str = None,
    function: str = None,
    request_id: str = None,
):
    """
    에러/예외 로그를 저장하는 함수
    """
    with Session(engine) as session:
        log = ErrorLog(
            message=message,
            error_type=error_type,
            status_code=status_code,
            stack_trace=stack_trace,
            module=module,
            function=function,
            request_id=request_id,
        )
        session.add(log)
        session.commit()


def add_system_log(
    level: str,
    message: str,
    module: str = None,
    function: str = None,
    line_number: int = None,
    request_id: str = None,
    platform: str = None,
    project: str = None,
    channel: str = None,
    user_id: str = None,
    core: str = None,
):
    """
    시스템 로그를 저장하는 함수
    """
    with Session(engine) as session:
        log = SystemLog(
            level=level,
            message=message,
            module=module,
            function=function,
            line_number=line_number,
            request_id=request_id,
            platform=platform,
            project=project,
            channel=channel,
            user_id=user_id,
            core=core,
        )
        session.add(log)
        session.commit()


if __name__ == "__main__":

    def drop_tables():
        """데이터베이스 테이블을 삭제하는 함수"""
        print("테이블 삭제 시작")
        try:
            SQLModel.metadata.drop_all(engine)
            print("테이블 삭제 완료")
        except Exception as e:
            print(f"테이블 삭제 오류: {str(e)}")
            raise

    def create_tables(drop_first: bool = False):
        """데이터베이스 테이블을 생성하는 함수

        Args:
            drop_first (bool): True인 경우 기존 테이블을 삭제 후 생성
        """
        if drop_first:
            drop_tables()

        print("테이블 생성 시작")
        try:
            SQLModel.metadata.create_all(engine)
            print("테이블 생성 완료")
        except Exception as e:
            print(f"테이블 생성 오류: {str(e)}")
            raise

    create_tables(True)
