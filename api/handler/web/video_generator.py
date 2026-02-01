from api.common.util.logger import log_exception, setup_logger
from api.core.provider.chat import chat_completion
from api.core.provider.image.veo import veo_image_generation

logger = setup_logger(__name__)


@log_exception(logger=logger)
async def generate_video_with_image(image_url: str, prompt: str) -> str:
    prompt_template = f"""
    You are a creative assistant.
    You are given an prompt(Input Prompt).
    You need to modify prompt to be more creative and interesting style of google veo2 in english.
    veo2 is a video generation model that can generate videos from images.
    you should only contain purpose of the Input Prompt.
    
    
    <Input Prompt>
    {prompt}
    </Input Prompt>
    """
    prompt = await chat_completion(user_message=prompt_template)

    prompt = prompt.content.replace('"', "")

    video_urls = await veo_image_generation(prompt=prompt, ref_image_url=image_url, model="veo-2")
    return video_urls[0]


@log_exception(logger=logger)
async def generate_video(prompt: str) -> str:
    prompt_template = f"""
    You are a creative assistant.
    You are given an prompt(Input Prompt).
    You need to modify prompt to be more creative and interesting style of google veo3 in english.
    veo3 is a video generation model that can generate videos from text.
    you should only contain purpose of the Input Prompt.
    
    <Input Prompt>
    {prompt}
    </Input Prompt>
    """
    prompt = await chat_completion(user_message=prompt_template)

    prompt = prompt.content.replace('"', "")
    print(prompt)
    video_urls = await veo_image_generation(prompt=prompt, model="veo-3")
    return video_urls[0]
