from fastapi import APIRouter, File, Query, UploadFile
from pydantic import BaseModel

from api.common.config.constant import PROJECT_NAME_MAP
from api.common.error.exception import BadRequestError
from api.common.util.logger import setup_logger
from api.handler.web.odbc import delete_s3_file, get_s3_dir_files, make_sql, upload_file

logger = setup_logger(__name__)

router = APIRouter()


class SqlRequest(BaseModel):
    textInput: str


class DeleteFileRequest(BaseModel):
    filename: str


@router.post("/upload_file")
async def _post_upload_file(files: list[UploadFile] = File(...), project: str = Query(...)):
    # 프로젝트 이름 확인
    if project not in PROJECT_NAME_MAP:
        raise BadRequestError(f"Invalid project name: {project}")

    return await upload_file(files, project)


@router.get("/list_files")
async def _list_files(project: str = Query(...)):
    """S3 버킷의 특정 경로 파일 목록 반환"""
    return get_s3_dir_files(project)


@router.delete("/delete_file")
async def _delete_file(request: DeleteFileRequest, project: str = Query(...)):
    """S3 버킷에서 파일 삭제"""
    return delete_s3_file(request.filename, project)


@router.post("/get_sql")
async def _post_make_sql(request: SqlRequest):
    """SQL 생성 요청"""
    prompt = f"요청 사항: {request.textInput}\n"

    return await make_sql(prompt)
