import base64
import io
import uuid

import boto3
import httpx
from fastapi import UploadFile
from PIL import Image

from api.common.config.setting import get_config
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)


def convert_jpeg_bytes_to_png_bytes(jpeg_bytes):
    # Load the image from bytes
    with io.BytesIO(jpeg_bytes) as jpeg_buffer:
        with Image.open(jpeg_buffer) as img:
            # Convert the image and store it in a bytes buffer
            with io.BytesIO() as png_buffer:
                img.convert("RGB").save(png_buffer, "PNG")
                png_data = png_buffer.getvalue()
    return png_data


def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


async def convert_file_to_s3_url(file: UploadFile, s3_dir: str = "generative/tmp") -> str:
    """파일을 S3에 업로드하고 S3 URL을 반환"""
    try:
        file_extension = file.filename.split(".")[-1].lower()
        s3_key = f"{s3_dir}/{uuid.uuid4()}.{file_extension}"
        file_content = await file.read()
        s3_resource = boto3.resource("s3")
        s3_bucket = get_config().S3_BUCKET

        # content_type이 None인 경우 파일 확장자에 따라 기본값 설정
        content_type = file.content_type
        if content_type is None:
            if file_extension == "png":
                content_type = "image/png"
            elif file_extension == "jpg" or file_extension == "jpeg":
                content_type = "image/jpeg"
            elif file_extension == "gif":
                content_type = "image/gif"
            elif file_extension == "webp":
                content_type = "image/webp"
            else:
                content_type = "application/octet-stream"

        s3_resource.Object(s3_bucket, s3_key).put(Body=file_content, ContentType=content_type)
        s3_resource.ObjectAcl(s3_bucket, s3_key).put(ACL="public-read")
        s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{s3_key}"

        logger.info(f"파일 S3 업로드 성공: {s3_url}")
        return s3_url

    except Exception as e:
        logger.error(f"파일 S3 업로드 중 오류 발생: {str(e)}")
        raise ServerError(f"파일 S3 업로드 실패: {str(e)}")


async def download_file_from_url(url: str, dest_path: str):
    """주어진 URL에서 파일을 다운로드하여 dest_path에 저장"""
    async with httpx.AsyncClient() as client:
        response = await client.get(url)
        response.raise_for_status()
        with open(dest_path, "wb") as f:
            f.write(response.content)
