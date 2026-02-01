import io
import json
import os
import urllib.request
import uuid
from typing import List, Optional

import boto3
import requests
from PIL import Image

from api.common.config.setting import get_common_key, get_config
from api.common.util.logger import log_core, log_exception, setup_logger
from api.core.provider.image import ImageResponse
from api.core.provider.image.util import get_s3_file_count

logger = setup_logger(__name__)


PIXELCUT_API_KEY = get_common_key().get("PIXELCUT_API_KEY")

config = get_config()
s3_bucket_name = config.S3_BUCKET


@log_core("media_generation")
@log_exception(logger=logger)
def pixelcut_remove_background(
    image_url: str, s3_prefix: Optional[str] = None, num_samples: int = 1
) -> list[ImageResponse]:
    """
    Removes the background from an image specified by a URL and uploads the result to S3.

    The process involves:
    1. Downloading the image from the given URL.
    2. Converting the image to PNG format.
    3. Uploading the PNG image to an S3 bucket to get a public URL.
    4. Sending this public URL to the Pixelcut API for background removal.
    5. Downloading the processed image (with background removed) from the URL provided by Pixelcut.
    6. Uploading the final processed image to S3 and returning its public URL.

    Args:
        image_url: The URL of the image to process.
        s3_dir_id: S3 directory ID for organizing images (optional, for madbot use).
        num_samples: Number of results to generate (default: 1).

    Returns:
        List of ImageResponse objects containing the public S3 URLs of images with background removed.

    Raises:
        Exception: If any step in the process fails, particularly API calls or S3 operations.
    """

    request_url = "https://api.developer.pixelcut.ai/v1/remove-background"

    headers = {"Content-Type": "application/json", "Accept": "application/json", "X-API-Key": PIXELCUT_API_KEY}

    image_data = urllib.request.urlopen(image_url).read()

    image = Image.open(io.BytesIO(image_data))
    output = io.BytesIO()
    image.save(output, format="PNG")
    png_data = output.getvalue()

    s3_resource = boto3.resource("s3")

    existing_file_count = get_s3_file_count(s3_prefix=s3_prefix)
    temp_uuid = str(uuid.uuid4())
    temp_file_path = os.path.join("generative/tmp/pixelcut", f"pixelcut_tmp_{temp_uuid}.png")

    s3_resource.Object(s3_bucket_name, temp_file_path).put(Body=png_data, ContentType="image/png")
    s3_resource.ObjectAcl(s3_bucket_name, temp_file_path).put(ACL="public-read")
    intermediate_s3_url = f"https://{s3_bucket_name}.s3.amazonaws.com/{temp_file_path}"

    results = []
    for i in range(num_samples):
        response = requests.post(request_url, headers=headers, json={"image_url": intermediate_s3_url, "format": "png"})
        response.raise_for_status()

        try:
            result_image_url = response.json()["result_url"]
            result_image_data = requests.get(result_image_url).content
        except (KeyError, requests.exception.RequestException) as e:
            logger.error(f"Error getting result image from Pixelcut: {e}. Response: {response.text}")
            raise Exception(f"Error getting result image from Pixelcut: {e}. Response: {response.text}")

        # 최종 파일 업로드
        image_idx = existing_file_count + i + 1
        image_uuid = str(uuid.uuid4())
        final_file_path = os.path.join(s3_prefix, f"{image_idx}_removed_background_{image_uuid}.png")

        s3_resource.Object(s3_bucket_name, final_file_path).put(Body=result_image_data, ContentType="image/png")
        s3_resource.ObjectAcl(s3_bucket_name, final_file_path).put(ACL="public-read")
        final_s3_url = f"https://{s3_bucket_name}.s3.amazonaws.com/{final_file_path}"

        results.append(
            ImageResponse(image_url=final_s3_url, image_idx=image_idx, model="pixelcut", prompt="Remove background")
        )

    return results


@log_core("media_generation")
@log_exception(logger=logger)
def pixelcut_upscale_image(
    image_url: str, s3_prefix: Optional[str] = None, num_samples: int = 1, scale: int = 2
) -> list[ImageResponse]:
    """
    Upscales an image specified by a URL and uploads the result to S3.

    The process involves:
    1. Downloading the image from the given URL.
    2. Converting the image to PNG format.
    3. Uploading the PNG image to an S3 bucket to get a public URL.
    4. Sending this public URL to the Pixelcut API for upscaling.
    5. Downloading the processed image (upscaled) from the URL provided by Pixelcut.
    6. Uploading the final processed image to S3 and returning its public URL.

    Args:
        image_url: The URL of the image to process.
        s3_prefix: S3 directory ID for organizing images (optional, for madbot use).
        num_samples: Number of results to generate (default: 1).
        scale: Upscale factor (2 or 4, default: 2).

    Returns:
        List of ImageResponse objects containing the public S3 URLs of upscaled images.

    Raises:
        Exception: If any step in the process fails, particularly API calls or S3 operations.
    """

    request_url = "https://api.developer.pixelcut.ai/v1/upscale"

    headers = {"Content-Type": "application/json", "Accept": "application/json", "X-API-Key": PIXELCUT_API_KEY}

    image_data = urllib.request.urlopen(image_url).read()

    image = Image.open(io.BytesIO(image_data))
    output = io.BytesIO()
    image.save(output, format="PNG")
    png_data = output.getvalue()

    s3_resource = boto3.resource("s3")

    existing_file_count = get_s3_file_count(s3_prefix=s3_prefix)

    temp_uuid = str(uuid.uuid4())
    temp_file_path = os.path.join("generative/tmp/pixelcut", f"pixelcut_tmp_{temp_uuid}.png")

    s3_resource.Object(s3_bucket_name, temp_file_path).put(Body=png_data, ContentType="image/png")
    s3_resource.ObjectAcl(s3_bucket_name, temp_file_path).put(ACL="public-read")
    intermediate_s3_url = f"https://{s3_bucket_name}.s3.amazonaws.com/{temp_file_path}"

    results = []
    for i in range(num_samples):
        response = requests.post(
            request_url, headers=headers, json={"image_url": intermediate_s3_url, "format": "png", "scale": scale}
        )
        response.raise_for_status()

        try:
            result_image_url = response.json()["result_url"]
            result_image_data = requests.get(result_image_url).content
        except (KeyError, requests.exceptions.RequestException) as e:
            logger.error(f"Error getting result image from Pixelcut: {e}. Response: {response.text}")
            raise Exception(f"Error getting result image from Pixelcut: {e}. Response: {response.text}")

        image_idx = existing_file_count + i + 1
        image_uuid = str(uuid.uuid4())
        final_file_path = os.path.join(s3_prefix, f"{image_idx}_upscaled_{image_uuid}.png")

        s3_resource.Object(s3_bucket_name, final_file_path).put(Body=result_image_data, ContentType="image/png")
        s3_resource.ObjectAcl(s3_bucket_name, final_file_path).put(ACL="public-read")
        final_s3_url = f"https://{s3_bucket_name}.s3.amazonaws.com/{final_file_path}"

        results.append(
            ImageResponse(
                image_url=final_s3_url, image_idx=image_idx, model="pixelcut", prompt=f"Upscale image (x{scale})"
            )
        )

    return results


@log_core("media_generation")
@log_exception(logger=logger)
def generate_background(image_url, scene="linen", prompt=None, negative_prompt=None) -> ImageResponse:
    url = "https://api.developer.pixelcut.ai/v1/generate-background"

    payload = {
        "image_url": image_url,
        "image_transform": {"scale": 1, "x_center": 0.5, "y_center": 0.5},
    }
    if prompt:
        payload["prompt"] = prompt
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt
    if not prompt and not negative_prompt and scene:
        payload["scene"] = scene

    payload = json.dumps(payload)

    headers = {"Content-Type": "application/json", "Accept": "application/json", "X-API-KEY": PIXELCUT_API_KEY}

    response = requests.request("POST", url, headers=headers, data=payload)
    result_url = response.json()["result_url"]

    # 프롬프트 생성
    if prompt:
        final_prompt = f"배경 생성: {prompt}"
    else:
        final_prompt = f"배경 생성: {scene} scene"

    return ImageResponse(image_url=result_url, image_idx=1, model="pixelcut", prompt=final_prompt)
