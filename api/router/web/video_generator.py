from fastapi import APIRouter

from api.handler.web.video_generator import generate_video, generate_video_with_image

router = APIRouter()


@router.get("/veo2-generate-video-with-image")
async def _get_veo2_generate_video_with_image_endpoint(image_url: str, prompt: str) -> str:
    return generate_video_with_image(image_url, prompt)


@router.get("/veo3-generate-video")
async def _get_veo3_generate_video_endpoint(prompt: str) -> str:
    return generate_video(prompt)
