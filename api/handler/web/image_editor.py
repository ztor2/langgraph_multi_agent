import http.client
import io
import json
import urllib.parse
import urllib.request
import uuid
from io import BytesIO

import boto3
import requests
from PIL import Image, ImageDraw, ImageFont

from api.common.config.setting import get_config
from api.common.util.logger import log_exception, setup_logger
from api.core.provider.image.flux import flux_image_generation, flux_resize_image

logger = setup_logger(__name__)

PIXELCUT_API_KEY = "sk_33e2bc76db9e41ec936274842cb0a936"

BANNERBEAR_PROJECT_API_KEY = "bb_pr_53908b7a78b456d078e3ad23ab9863"
BANNERBEAR_BASE_URL = "https://api.bannerbear.com"
BANNERBEAR_SYNC_BASE_URL = "https://sync.api.bannerbear.com"


@log_exception(logger=logger)
def remove_background_with_photoroom(image_url):
    conn = http.client.HTTPSConnection("image-api.photoroom.com")

    headers = {
        "Accept": "image/png, application/json",
        "x-api-key": "sandbox_sk_pr_28ed0bc4e74f691555fd26001b0ff4e6ae2bc8b3",
    }

    # URL encode the image_url parameter
    encoded_image_url = urllib.parse.quote(image_url, safe="")
    request_path = f"/v2/edit?imageUrl={encoded_image_url}&removeBackground=true"

    conn.request(
        "GET",
        request_path,
        headers=headers,
    )

    res = conn.getresponse()
    data = res.read()

    if res.status == 200 and "image/png" in res.getheader("Content-Type", ""):
        # Upload to S3 instead of saving locally
        s3_bucket = get_config().S3_BUCKET
        s3_resource = boto3.resource("s3")
        file_path = f"generative/images/photoroom/remove_background/photoroom_remove_background_{str(uuid.uuid4())}.png"

        s3_resource.Object(s3_bucket, file_path).put(Body=data, ContentType="image/png")
        s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
        s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

        conn.close()
        return s3_url
    else:
        conn.close()
        raise Exception(f"Failed to remove background with Photoroom. Status: {res.status}")


@log_exception(logger=logger)
def remove_background(image_url):
    request_url = f"https://api.developer.pixelcut.ai/v1/remove-background"

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-API-Key": PIXELCUT_API_KEY,
    }

    # Download image from URL
    image_data = urllib.request.urlopen(image_url).read()

    # Convert JPEG to PNG
    image = Image.open(io.BytesIO(image_data))
    output = io.BytesIO()
    image.save(output, format="PNG")
    png_data = output.getvalue()

    s3_resource = boto3.resource("s3")
    file_path = f"generative/images/feed/remove_background_{str(uuid.uuid4())}.png"

    s3_bucket = get_config().S3_BUCKET
    s3_resource.Object(s3_bucket, file_path).put(Body=png_data, ContentType="image/png")

    s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
    s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

    response = requests.post(request_url, headers=headers, json={"image_url": s3_url, "format": "png"})
    # Download image from result URL
    try:
        result_image_url = response.json()["result_url"]
        result_image_data = requests.get(result_image_url).content
    except Exception as e:
        logger.error(f"Error getting result image URL: {e} response: {response.json()}")
        raise Exception(f"Error getting result image URL: {e} response: {response.json()}")

    s3_resource = boto3.resource("s3")
    file_path = f"generative/images/feed/remove_background_{str(uuid.uuid4())}.png"
    s3_resource.Object(s3_bucket, file_path).put(Body=result_image_data, ContentType="image/png")

    s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
    s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

    return s3_url


def generate_background_with_photoroom(image_url: str, background_prompt: str) -> str:
    """Generate a new background for an image.

    This endpoint takes an image URL and an optional background_prompt, generates a new background
    based on the background_prompt (if provided), and returns a URL to the processed image.
    """

    conn = http.client.HTTPSConnection("image-api.photoroom.com")

    headers = {
        "Accept": "image/png, application/json",
        "x-api-key": "sandbox_sk_pr_28ed0bc4e74f691555fd26001b0ff4e6ae2bc8b3",
    }

    # URL encode the image_url parameter
    encoded_image_url = urllib.parse.quote(image_url, safe="")
    encoded_background_pompt = urllib.parse.quote(background_prompt, safe="")
    request_path = f"/v2/edit?imageUrl={encoded_image_url}&background.prompt={encoded_background_pompt}"

    conn.request(
        "GET",
        request_path,
        headers=headers,
    )

    res = conn.getresponse()
    data = res.read()

    if res.status == 200 and "image/png" in res.getheader("Content-Type", ""):
        # Upload to S3 instead of saving locally
        s3_bucket = get_config().S3_BUCKET
        s3_resource = boto3.resource("s3")
        file_path = f"generative/images/feed/photoroom_background_{str(uuid.uuid4())}.png"

        s3_resource.Object(s3_bucket, file_path).put(Body=data, ContentType="image/png")
        s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
        s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

        logger.info(f"Image uploaded to S3: {s3_url}")
        conn.close()
        return s3_url
    else:
        logger.error(f"HTTP Client request failed or did not return an image. Status: {res.status}")
        try:
            error_message = data.decode("utf-8")
            logger.error(f"Error response: {error_message}")
        except UnicodeDecodeError:
            logger.error("Response data is not valid UTF-8 (could be an error image or other binary).")
        finally:
            conn.close()
        raise Exception(f"Failed to generate background with Photoroom. Status: {res.status}")


async def generate_background(image_url: str, prompt: str = "") -> str:
    results = await flux_image_generation(
        prompt=prompt, ref_image_url=image_url, num_samples=1, s3_prefix="generative/images"
    )
    return results[0]["url"]


async def resize_image(image_url: str, width: int, height: int) -> str:
    results = await flux_resize_image(image_url=image_url, target_width=width, target_height=height, num_samples=1)
    return results[0]["url"]


def add_logo_to_image(image_url):
    # Download the image from URL
    response = requests.get(image_url)
    image = Image.open(BytesIO(response.content))

    # Open and resize logo
    logo = Image.open("practice/feed_image_gen/logo.jpg")

    # Calculate logo size (20% of main image width)
    logo_size = int(image.width * 0.1)
    logo = logo.resize((logo_size, logo_size))

    # Calculate position for top-right placement
    position = (20, 20)

    # Paste logo onto main image
    if logo.mode == "RGBA":
        image.paste(logo, position, logo)
    else:
        image.paste(logo, position)

    # Add text to bottom right
    draw = ImageDraw.Draw(image)
    text = "첫구매 시 100원부터~"

    # Load a Korean font
    font_size = int(image.width * 0.05)  # Scale font size relative to image width
    try:
        font = ImageFont.truetype("NanumGothic-Bold.ttf", font_size)
    except:
        font = ImageFont.load_default()

    # Get text size
    text_bbox = draw.textbbox((0, 0), text, font=font)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]

    # Calculate position (15 pixels from right and bottom edges)
    text_x = image.width - text_width - 20
    text_y = image.height - text_height - 20

    # Draw text with white color and black outline for visibility
    draw.text((text_x - 1, text_y - 1), text, font=font, fill="black")
    draw.text((text_x + 1, text_y - 1), text, font=font, fill="black")
    draw.text((text_x - 1, text_y + 1), text, font=font, fill="black")
    draw.text((text_x + 1, text_y + 1), text, font=font, fill="black")
    draw.text((text_x, text_y), text, font=font, fill="white")

    # Save to BytesIO
    output = BytesIO()
    image.save(output, format="PNG")
    png_data = output.getvalue()

    # Upload to S3
    s3_bucket = get_config().S3_BUCKET
    s3_resource = boto3.resource("s3")
    file_path = f"generative/images/feed/with_logo_{uuid.uuid4()}.png"
    s3_resource.Object(s3_bucket, file_path).put(Body=png_data, ContentType="image/png")

    s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
    s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

    return s3_url


def generate_templated_image_with_photoroom(
    image_url: str, templateId: str, background_prompt: str | None = None
) -> str:
    """Generate a new background for an image.

    This endpoint takes an image URL and an optional prompt, generates a new background
    based on the prompt (if provided), and returns a URL to the processed image.
    """

    conn = http.client.HTTPSConnection("image-api.photoroom.com")

    headers = {
        "Accept": "image/png, application/json",
        "x-api-key": "sandbox_sk_pr_28ed0bc4e74f691555fd26001b0ff4e6ae2bc8b3",
    }

    # URL encode the image_url parameter
    encoded_image_url = urllib.parse.quote(image_url, safe="")
    encoded_background_pompt = urllib.parse.quote(background_prompt, safe="") if background_prompt else ""

    # request_path = f"/v2/edit?imageUrl={encoded_image_url}&templateId=48f46e80-a5b3-4f31-b55e-55b3da1ffba7"
    request_path = f"/v2/edit?imageUrl={encoded_image_url}&templateId={templateId}&removeBackground=false&background.scaling=fill&background.prompt={encoded_background_pompt}"

    conn.request(
        "GET",
        request_path,
        headers=headers,
    )

    res = conn.getresponse()
    data = res.read()

    if res.status == 200 and "image/png" in res.getheader("Content-Type", ""):
        # Upload to S3 instead of saving locally
        s3_bucket = get_config().S3_BUCKET
        s3_resource = boto3.resource("s3")
        file_path = f"generative/images/feed/photoroom_background_{str(uuid.uuid4())}.png"

        s3_resource.Object(s3_bucket, file_path).put(Body=data, ContentType="image/png")
        s3_resource.ObjectAcl(s3_bucket, file_path).put(ACL="public-read")
        s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{file_path}"

        logger.info(f"Image uploaded to S3: {s3_url}")
        conn.close()
        return s3_url
    else:
        try:
            error_message = data.decode("utf-8")
            logger.error(f"Error response: {error_message}")
            conn.close()
            raise Exception(f"Failed to generate background with Photoroom: {error_message}")
        except UnicodeDecodeError:
            logger.error("Response data is not valid UTF-8 (could be an error image or other binary).")
            conn.close()
            raise Exception("Failed to generate background with Photoroom: Invalid response format")


@log_exception(logger=logger)
def get_template_sets_with_bannerbear():
    url = f"{BANNERBEAR_BASE_URL}/v2/template_sets"
    headers = {"Authorization": f"Bearer {BANNERBEAR_PROJECT_API_KEY}"}
    response = requests.get(url, headers=headers)
    response.raise_for_status()  # Raise an exception for bad status codes
    template_sets = response.json()
    template_sets_list = []
    for template_set in template_sets:
        template_sets_list.append(
            {
                "template_set_id": template_set["uid"],
                "template_set_name": template_set["name"],
                "templates": [
                    {
                        "name": template["name"],
                        "preview_url": template["preview_url"],
                    }
                    for template in template_set["templates"]
                ],
                "available_modifications": template_set["available_modifications"],
            }
        )
    return template_sets_list


@log_exception(logger=logger)
def create_collection_with_bannerbear(template_set_id: str, image_url: str) -> list[dict[str, str]]:
    url = f"{BANNERBEAR_SYNC_BASE_URL}/v2/collections"
    headers = {"Authorization": f"Bearer {BANNERBEAR_PROJECT_API_KEY}"}
    payload = {
        "template_set": template_set_id,
        "modifications": [
            {
                "name": "image_container",
                "image_url": image_url,
            },
        ],
    }
    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()  # Raise an exception for bad status codes
    templated_images = []
    images_response = response.json()["images"]

    for image_response in images_response:
        templated_images.append(
            {"template_name": image_response["template_name"], "image_url": image_response["image_url"]}
        )

    return templated_images


@log_exception(logger=logger)
async def modify_image_with_flux(image_url: str, prompt: str) -> str:
    result = await flux_image_generation(prompt=prompt, ref_image_url=image_url, s3_prefix="generative/images")
    return result[0]["url"]
