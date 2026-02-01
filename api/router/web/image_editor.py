from typing import Dict, NoReturn

from fastapi import APIRouter

from api.common.error.exception import NotFoundError, ServerError
from api.handler.web.image_editor import (
    add_logo_to_image,
    create_collection_with_bannerbear,
    generate_background,
    get_template_sets_with_bannerbear,
    modify_image_with_flux,
    remove_background,
    resize_image,
)

router = APIRouter()


def validate_image_url(image_url: str) -> None:
    """Validate that an image URL is not empty or whitespace.
    Args:
        image_url: The URL string to validate
    Raises:
        HTTPException: If the URL is empty or contains only whitespace
    """
    if not image_url or not image_url.strip():
        raise NotFoundError("이미지 URL은 비어있을 수 없습니다.")


def handle_creative_error(e: Exception) -> NoReturn:
    """Handle common creative service errors uniformly.

    This function provides consistent error handling across all creative endpoints
    by logging the error and raising an HTTPException with a formatted message.

    Args:
        e: The exception that was caught

    Raises:
        HTTPException: Always raised with status code 500 and formatted error message
    """
    raise ServerError(f"서버 오류가 발생했습니다: {e}")


@router.get("/remove-background")
async def _get_remove_background(image_url: str) -> Dict[str, str]:
    """Remove the background from an image.

    This endpoint takes an image URL, processes it to remove the background,
    and returns a URL to the processed image. It uses an external service
    for background removal.

    Args:
        image_url: The URL of the image to process

    Returns:
        dict: A dictionary containing the URL of the processed image
            {
                "image_url": "https://example.com/processed-image.png"
            }

    Raises:
        HTTPException: If the input URL is invalid or processing fails
    """
    validate_image_url(image_url)

    try:
        result_url = remove_background(image_url)
        return {"image_url": result_url}
    except Exception as e:
        handle_creative_error(e)


@router.get("/generate-background")
async def _get_generate_background(
    image_url: str,
    prompt: str,
) -> Dict[str, str]:
    """Generate a new background for an image.

    This endpoint takes an image URL and an prompt, generates a new background
    based on the prompt

    Args:
        image_url: The URL of the image to process
        prompt: text prompt to guide background generation

    Returns:
        dict: A dictionary containing the URL of the processed image
            {
                "image_url": "https://example.com/processed-image.png"
            }

    Raises:
        HTTPException: If the input URL is invalid or processing fails
    """
    validate_image_url(image_url)

    try:
        result_url = await generate_background(image_url, prompt)
        return {"image_url": result_url}
    except Exception as e:
        handle_creative_error(e)


@router.get("/add-logo-to-image")
async def _get_add_logo_to_image(image_url: str) -> Dict[str, str]:
    """Add the company logo to an image.

    This endpoint takes an image URL and overlays the company logo onto it
    in a visually appealing way.

    Args:
        image_url: The URL of the image to process

    Returns:
        dict: A dictionary containing the URL of the processed image
            {
                "image_url": "https://example.com/processed-image.png"
            }

    Raises:
        HTTPException: If the input URL is invalid or processing fails
    """
    validate_image_url(image_url)

    try:
        result_url = await add_logo_to_image(image_url)
        return {"image_url": result_url}
    except Exception as e:
        handle_creative_error(e)


@router.get("/get-template-sets-with-bannerbear")
async def _get_template_sets_with_bannerbear() -> Dict[str, list]:
    """Get template sets with Bannerbear.

    This endpoint retrieves template sets from Bannerbear.

    Returns:
        dict: A dictionary containing the template sets
            {
                "template_sets": [
                    {
                        "template_set_id": "string",
                        "template_set_name": "string",
                        "templates": [
                            {
                                "name": "string",
                                "preview_url": "string"
                            }
                        ],
                        "available_modifications": []
                    }
                ]
            }
    """
    try:
        result = get_template_sets_with_bannerbear()
        return {"template_sets": result}
    except Exception as e:
        handle_creative_error(e)


@router.get("/create-collection-with-bannerbear")
async def _get_create_collection_with_bannerbear(template_set_id: str, image_url: str) -> Dict[str, list]:
    """Create a collection with Bannerbear.

    This endpoint creates a collection of images using Bannerbear templates.

    Returns:
        dict: A dictionary containing the list of generated image URLs
            {
                "templated_images": [
                    {
                        "template_name": "string",
                        "image_url": "string"
                    }
                ]
            }

    Raises:
        HTTPException: If processing fails
    """
    try:
        result = create_collection_with_bannerbear(template_set_id, image_url)
        return {"templated_images": result}
    except Exception as e:
        handle_creative_error(e)


@router.get("/modify-image-with-flux")
async def _get_modify_image_with_flux(image_url: str, prompt: str) -> Dict[str, str]:
    """Modify an image with Flux.

    This endpoint modifies an image with Flux.
    """
    try:
        result = await modify_image_with_flux(image_url, prompt)
        return {"image_url": result}
    except Exception as e:
        handle_creative_error(e)


@router.get("/resize-image")
async def _get_resize_image(image_url: str, width: int, height: int) -> Dict[str, str]:
    """Resize an image.

    This endpoint resizes an image to the specified dimensions.
    """
    try:
        result = await resize_image(image_url, width, height)
        return {"image_url": result}
    except Exception as e:
        handle_creative_error(e)
