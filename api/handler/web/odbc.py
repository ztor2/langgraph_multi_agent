import asyncio
import io
import time
from collections import namedtuple

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import UploadFile
from fastapi.responses import JSONResponse

from api.common.config.constant import (
    MUSINSA_REF_SCHEMA,
    MUSINSA_VIEW_UPDATE_QUERY,
    PROJECT_NAME_MAP,
    SAMSUNGFIRE_SA_MEDIA_COLUMN_MAPPING,
    SAMSUNGSEC_COLUMN_MAPPING,
    SAMSUNGSEC_SQL_PROMPT,
)
from api.common.error.exception import BadRequestError, ServerError
from api.common.util.logger import setup_logger
from api.common.util.text import athena_sanitize_text
from api.core.provider.chat import chat_completion

DataType = namedtuple("DataType", ["type"])

logger = setup_logger(__name__)


def _get_column_mapping(df: pd.DataFrame, project: str) -> dict:
    """프로젝트별 컬럼명 매핑 생성"""
    if project == "삼성생명SA 매체":
        return SAMSUNGFIRE_SA_MEDIA_COLUMN_MAPPING

    if project == "삼성증권":
        new_columns = {}
        for col in df.columns:
            if col == "■ 키워드 축약용 (소재)":
                sanitized_col = "keyword_abbreviation_creative"
            else:
                sanitized_col = athena_sanitize_text(col)

            final_col = SAMSUNGSEC_COLUMN_MAPPING.get(sanitized_col, sanitized_col)
            new_columns[col] = final_col
        return new_columns

    return {}


def _infer_schema(df: pd.DataFrame, column_mapping: dict, project: str) -> pa.Schema:
    """프로젝트별 스키마 추론"""
    if column_mapping:
        df = df.rename(columns=column_mapping)

    if project == "삼성증권":
        return pa.schema([pa.field(col, pa.string()) for col in df.columns])

    if project == "무신사":
        updated_schema = MUSINSA_REF_SCHEMA.copy()
        for col in df.columns:
            if col not in updated_schema:
                if pd.api.types.is_numeric_dtype(df[col]):
                    updated_schema[col] = DataType(pa.float64())
                else:
                    updated_schema[col] = DataType(pa.string())
        return pa.schema([(col, dtype.type) for col, dtype in updated_schema.items()])

    schema_fields = []
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            schema_fields.append(pa.field(col, pa.float64()))
        else:
            schema_fields.append(pa.field(col, pa.string()))

    return pa.schema(schema_fields)


def _process_chunk(chunk_df: pd.DataFrame, column_mapping: dict, schema: pa.Schema, project: str) -> pa.Table:
    """청크 데이터 처리 및 PyArrow 테이블 변환"""
    if column_mapping:
        chunk_df = chunk_df.rename(columns=column_mapping)

    if project == "삼성증권":
        chunk_df = chunk_df.fillna("-")
        return pa.Table.from_pandas(chunk_df.astype(str), schema=schema, preserve_index=False)

    for field in schema:
        col = field.name
        if col not in chunk_df.columns:
            continue

        if pa.types.is_floating(field.type):
            chunk_df[col] = pd.to_numeric(chunk_df[col], errors="coerce").astype(float)
        else:
            chunk_df[col] = chunk_df[col].astype(str)

    return pa.Table.from_pandas(chunk_df, schema=schema, preserve_index=False)


async def upload_file(files: list[UploadFile], project: str):
    """S3에 파일 업로드"""
    s3_client = boto3.client("s3")
    filenames = []
    errors = []

    for file in files:

        bucket = "ad-campaigns-data"
        prefix = PROJECT_NAME_MAP[project]

        try:
            contents = await file.read()

            first_chunk = pd.read_csv(io.StringIO(contents.decode("utf-8")), nrows=1000)
            column_mapping = _get_column_mapping(first_chunk, project)
            schema = _infer_schema(first_chunk, column_mapping, project)

            parquet_filename = file.filename.replace(".csv", ".parquet")
            s3_key = f"{prefix}/{parquet_filename}"

            chunk_size = 50000
            reader = pd.read_csv(io.StringIO(contents.decode("utf-8")), chunksize=chunk_size)

            parquet_writer = None
            temp_tables = []

            for chunk_df in reader:
                processed_chunk = _process_chunk(chunk_df, column_mapping, schema, project)
                temp_tables.append(processed_chunk)

                if len(temp_tables) >= 5:
                    combined_table = pa.concat_tables(temp_tables)

                    if parquet_writer is None:
                        parquet_buffer = io.BytesIO()
                        parquet_writer = pq.ParquetWriter(parquet_buffer, combined_table.schema, compression="snappy")

                    parquet_writer.write_table(combined_table)
                    temp_tables = []

            if temp_tables:
                combined_table = pa.concat_tables(temp_tables)
                if parquet_writer is None:
                    parquet_buffer = io.BytesIO()
                    parquet_writer = pq.ParquetWriter(parquet_buffer, combined_table.schema, compression="snappy")
                parquet_writer.write_table(combined_table)

            if parquet_writer:
                parquet_writer.close()
                parquet_buffer.seek(0)

                s3_client.put_object(
                    Bucket=bucket, Key=s3_key, Body=parquet_buffer.getvalue(), ContentType="application/octet-stream"
                )

            filenames.append(file.filename)
            logger.info(f"{file.filename} 파일 업로드 완료")

        except Exception as e:
            logger.error(f"{file.filename} 파일 업로드 변환 오류 발생: {str(e)}")
            errors.append(f"{file.filename} 파일 업로드 변환 오류 발생: {str(e)}")

    await asyncio.sleep(2)

    # athena table schema update (AWS Glue Crawler)
    glue_client = boto3.client("glue")
    crawler_name = prefix.replace("-", "_") + "_crawler"

    try:
        glue_client.start_crawler(Name=crawler_name)

        # update view (if needed)
        if project == "무신사":
            asyncio.create_task(check_crawler_and_execute_query(crawler_name, bucket, project))

    except Exception as e:
        logger.error(f"Glue Crawler {crawler_name} 실행 오류: {str(e)}")
        errors.append(f"Glue Crawler {crawler_name} 실행 오류: {str(e)}")

    if len(errors) == 0:
        return JSONResponse(content={"filenames": filenames, "errors": None, "success": True}, status_code=200)
    else:
        return JSONResponse(content={"filenames": filenames, "errors": errors, "success": False}, status_code=400)


def apply_schema(df: pd.DataFrame, schema_dict: dict):
    updated_schema = schema_dict.copy()

    for col in df.columns:
        if col not in updated_schema:
            if pd.api.types.is_numeric_dtype(df[col]):
                inferred_type = pa.float64()
                df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
            else:
                inferred_type = pa.string()
                df[col] = df[col].astype(str)

            updated_schema[col] = DataType(inferred_type)

    for col, dtype in updated_schema.items():
        if col in df.columns:
            try:
                if pa.types.is_string(dtype.type):
                    df[col] = df[col].astype(str)
                elif pa.types.is_floating(dtype.type):
                    df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
            except Exception as e:
                logger.error(f"{col} 컬럼을 {dtype.type} 타입으로 변환에 실패: {e}")

    schema = pa.schema([(col, dtype.type) for col, dtype in updated_schema.items()])
    return pa.Table.from_pandas(df, schema=schema, preserve_index=False)


async def check_crawler_completion(crawler_name: str, timeout_min: int = 3):
    """크롤러 완료까지 대기"""
    glue_client = boto3.client("glue")
    timeout_sec = timeout_min * 60
    start_time = time.time()

    while time.time() - start_time < timeout_sec:
        try:
            response = glue_client.get_crawler(Name=crawler_name)
            state = response["Crawler"]["State"]

            logger.info(f"크롤러 {crawler_name} 상태: {state}")

            if state in ["READY", "STOPPING"]:
                return True
            elif state == "RUNNING":
                await asyncio.sleep(5)  # 10초에서 5초로 단축
                continue
            else:
                logger.error(f"크롤러 {crawler_name} 상태 확인 예외 발생: {state}")
                return False

        except Exception as e:
            logger.error(f"크롤러 상태 확인 오류: {str(e)}")
            return False

    logger.error(f"크롤러 {crawler_name} 상태 확인 대기 시간 초과")
    return False


async def execute_athena_query(query: str, bucket: str, timeout_minutes: int = 5):
    """Athena 쿼리 실행"""
    athena_client = boto3.client("athena")
    response = athena_client.start_query_execution(
        QueryString=query, ResultConfiguration={"OutputLocation": f"s3://{bucket}/athena-results/"}
    )
    query_execution_id = response["QueryExecutionId"]

    timeout_seconds = timeout_minutes * 60
    start_time = time.time()

    while time.time() - start_time < timeout_seconds:
        response = athena_client.get_query_execution(QueryExecutionId=query_execution_id)
        state = response["QueryExecution"]["Status"]["State"]
        logger.info(f"Athena 쿼리 {query_execution_id} 상태: {state}")
        if state in ["SUCCEEDED", "FAILED", "CANCELLED"]:
            break
        await asyncio.sleep(1)

    if time.time() - start_time >= timeout_seconds:  # 실행 중인 쿼리 취소 시도
        logger.error(f"Athena 쿼리 {query_execution_id} 대기 시간 초과 ({timeout_minutes}분)")
        try:
            athena_client.stop_query_execution(QueryExecutionId=query_execution_id)
            logger.info(f"Athena 쿼리 {query_execution_id} 취소 요청 완료")
        except Exception as e:
            logger.error(f"Athena 쿼리 {query_execution_id} 취소 실패: {str(e)}")
        return "TIMEOUT"

    return state


async def check_crawler_and_execute_query(crawler_name: str, bucket: str, project: str):
    """백그라운드에서 크롤러 완료 대기 및 뷰 업데이트 실행(현재는 무신사 프로젝트용)"""
    try:
        logger.info(f"Glue Crawler {crawler_name} 실행 시작")
        crawler_success = await check_crawler_completion(crawler_name)
        if crawler_success:
            logger.info(f"Glue Crawler {crawler_name} 실행 완료")

            query_state = await execute_athena_query(MUSINSA_VIEW_UPDATE_QUERY, bucket)
            if query_state == "SUCCEEDED":
                logger.info(f"{project} 뷰 업데이트 완료")
            else:
                logger.error(f"{project} 뷰 업데이트 실패 또는 시간 초과: {query_state}")
        else:
            logger.error(f"Glue Crawler {crawler_name} 실행 실패")

    except Exception as e:
        logger.error(f"크롤러 또는 뷰 업데이트 오류: {str(e)}")


def get_s3_dir_files(project: str):
    """S3 버킷의 특정 경로 파일 목록 반환"""
    if project not in PROJECT_NAME_MAP:
        logger.error(f"file list error: '{project}' project not found")
        raise BadRequestError(f"file list error: '{project}' project not found")

    bucket = "ad-campaigns-data"
    prefix = PROJECT_NAME_MAP[project]

    if not prefix.endswith("/"):
        prefix += "/"

    try:
        s3_client = boto3.client("s3")
        response = s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/")

        filenames = []
        if "Contents" in response:
            for obj in response["Contents"]:
                key = obj["Key"]
                filename = key[len(prefix) :]

                if filename and "/" not in filename:
                    filenames.append(filename)

        return {"filenames": filenames, "errors": None, "success": True}

    except Exception as e:
        logger.error(f"파일 목록 반환 오류 발생: {str(e)}")
        return {"filenames": [], "errors": [str(e)], "success": False}


def delete_s3_file(filename: str, project: str):
    """S3 버킷에서 파일 삭제"""
    if project not in PROJECT_NAME_MAP:
        raise BadRequestError(f"file delete error: '{project}' project not found")

    if filename.startswith("/"):
        filename = filename[1:]

    try:
        s3_client = boto3.client("s3")

        bucket = "ad-campaigns-data"
        file_key = f"{PROJECT_NAME_MAP[project]}/{filename}"

        logger.info(f"{bucket} 버킷에서 다음 파일을 삭제합니다: {file_key}")

        try:
            s3_client.head_object(Bucket=bucket, Key=file_key)
        except Exception as e:
            raise BadRequestError(f"file delete error: {e}")

        s3_client.delete_object(Bucket=bucket, Key=file_key)

        return {"filename": filename, "message": f"{filename} 파일이 성공적으로 삭제되었습니다.", "success": True}

    except Exception as e:
        raise ServerError(f"file delete error: {e}")


async def make_sql(prompt: str):
    """SQL 생성 요청"""
    prompt = "위의 사용자 요청 사항을 바탕으로 AWS Athena에서 실행 가능한 SQL을 작성해줘. 반드시 추가 설명 없이, SQL 문만 반환해줘."
    prompt += SAMSUNGSEC_SQL_PROMPT

    try:
        message = await chat_completion(user_message=prompt)
        generated_sql = message.content.strip('"').strip("```").strip("\n")
        logger.info(f"SQL 생성 성공: {str(generated_sql)}")
        return {"generated_sql": generated_sql}

    except Exception as e:
        raise ServerError(f"sql generation error: {e}")
