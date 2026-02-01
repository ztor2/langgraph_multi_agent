import datetime

from sqlalchemy import create_engine, text

from api.common.config.setting import get_db_samsungfire_key, get_db_samsunglife_key
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)


def drop_old_tables_samsungfire():
    db_user = get_db_samsungfire_key()["DB_USER"]
    db_password = get_db_samsungfire_key()["DB_PASSWORD"]
    db_host = get_db_samsungfire_key()["DB_HOST"]
    db_port = get_db_samsungfire_key()["DB_PORT"]
    db_name = get_db_samsungfire_key()["DB_NAME"]

    engine = create_engine(f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}")

    t = datetime.datetime.now() - datetime.timedelta(days=3)
    logger.info(f"{t} 시점 이전의 테이블을 삭제합니다.")
    with engine.begin() as c:
        old_tables = c.execute(text("SELECT table_name FROM table_metadata WHERE cdate < :t"), {"t": t}).fetchall()
        for row in old_tables:
            table_name = row[0]
            try:
                c.execute(text("DROP TABLE IF EXISTS {} CASCADE;".format(table_name)))
                c.execute(text("DELETE FROM table_metadata WHERE table_name = :table_name"), {"table_name": table_name})
                logger.info(f"테이블 삭제 완료: {table_name}")
            except Exception as e:
                logger.exception(f"테이블 삭제 오류({table_name}): {e}")


def drop_old_tables_samsunglife():
    db_user = get_db_samsunglife_key()["DB_USER"]
    db_password = get_db_samsunglife_key()["DB_PASSWORD"]
    db_host = get_db_samsunglife_key()["DB_HOST"]
    db_port = get_db_samsunglife_key()["DB_PORT"]
    db_name = get_db_samsunglife_key()["DB_NAME"]

    engine = create_engine(f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}")

    t = datetime.datetime.now() - datetime.timedelta(days=3)
    logger.info(f"{t} 시점 이전의 테이블을 삭제합니다.")
    with engine.begin() as c:
        old_tables = c.execute(text("SELECT table_name FROM table_metadata WHERE cdate < :t"), {"t": t}).fetchall()
        for row in old_tables:
            table_name = row[0]
            try:
                c.execute(text("DROP TABLE IF EXISTS {} CASCADE;".format(table_name)))
                c.execute(text("DELETE FROM table_metadata WHERE table_name = :table_name"), {"table_name": table_name})
                logger.info(f"테이블 삭제 완료: {table_name}")
            except Exception as e:
                logger.exception(f"테이블 삭제 오류({table_name}): {e}")


def delete_old_event_log():
    """생성 후 일주일이 지난 이벤트 로그 데이터 삭제"""
    from api.database.client import engine

    cutoff_date = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
    logger.info(f"{cutoff_date} 이전의 event_log 데이터를 삭제합니다.")

    with engine.begin() as connection:
        try:
            result = connection.execute(
                text("DELETE FROM event_log WHERE created_at < :cutoff_date"),
                {"cutoff_date": cutoff_date},
            )
            logger.info(f"{result.rowcount} event logs deleted")
        except Exception as e:
            logger.exception(f"Error occurred while deleting event logs: {e}")
