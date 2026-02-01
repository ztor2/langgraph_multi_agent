import json
from enum import Enum

import anthropic
from openai import OpenAI

from api.common.config.setting import get_common_key
from api.common.util.logger import log_core, setup_logger
from api.common.util.url import fetch_url_content
from api.core.prompt.copy import (
    DEFAULT_PROMPT,
    DRGROOT_GOOGLE_PROMPT,
    KOLONMALL_META_PROMPT,
    OHOU_NAVERSA_PROMPT,
    POSTY_BIZBOARD_PROMPT,
    ZIGZAG_NAVERSA_PROMPT,
)
from api.core.provider.chat import chat_completion

logger = setup_logger(__name__)


class Model(Enum):
    KOLONMALL_META = ["코오롱몰", "ft:gpt-3.5-turbo-1106:dct::9ivtCSNI", KOLONMALL_META_PROMPT]
    POSTY_BIZBOARD = ["포스티", "ft:gpt-3.5-turbo-1106:dct::9TJsVGOF", POSTY_BIZBOARD_PROMPT]
    ZIGZAG_NAVERSA = ["지그재그", "ft:gpt-3.5-turbo-1106:dct::9TJuckOp", ZIGZAG_NAVERSA_PROMPT]
    OHOU_NAVERSA = ["오늘의집", "ft:gpt-3.5-turbo-1106:dct::9TJtRR0c", OHOU_NAVERSA_PROMPT]
    DRGROOT_GOOGLE = ["닥터그루트", "ft:gpt-3.5-turbo-1106:dct::9jNq9sLu", DRGROOT_GOOGLE_PROMPT]
    DEFAULT = ["Default", "gpt-5-mini", DEFAULT_PROMPT]


advertiser_to_model = {model.value[0]: model for model in Model if model.value[0] != "Default"}

assistant_id = "asst_RKu2rueCgl6CTBqLGRluY0ol"


@log_core("adcopy_generation")
def copy_completion_prompt(prompt: str, model: str, temperature: float = 1, json: bool = False) -> str:
    """
    OpenAI API를 사용하여 광고 카피를 생성하는 함수

    Parameters:
    prompt (str): OpenAI API에 전달할 프롬프트
    model (str): 사용할 파인튜닝 모델 ID
    temperature (float): 샘플링 온도

    Returns:
    str: OpenAI API의 응답
    """
    gpt = OpenAI()
    messages = [
        {
            "role": "system",
            "content": """너는 광고 카피 작성에 특화된 창의적인 광고 카피라이터야.
창의적이고 신선한 표현이 들어있는 광고 카피를 작성해줘""",
        },
        {"role": "user", "content": prompt},
    ]

    kwargs = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }

    if json:
        kwargs["response_format"] = {"type": "json_object"}

    response = gpt.chat.completions.create(**kwargs)

    return response.choices[0].message.content


@log_core("adcopy_generation")
async def request_to_copy_gpt(request: str, url: str = "") -> str:
    """
    Parameters:
    request (str): 광고 카피 생성 요청

    Returns:
    str: 생성된 광고 카피
    """
    number_check_prompt = f"""광고 카피 생성을 요청하는 프롬프트를 작성하고 있습니다. 만약 프롬프트에 요청하는 카피수가 명시되어 있으면 프롬프트를 그대로 반환해주고, 만약 카피수가 명시되어 있지 않다면 프롬프트에 광고 카피는 5개 생성해달라는 문장을 추가하여 반환해주세요.
프롬프트: {request}
        
"""
    number_check_prompt += """return JSON format:
    {
        {
            "prompt": "프롬프트",  # 만약 프롬프트에 요청하는 카피수가 명시되어 있으면 프롬프트를 그대로 반환해주고, 만약 카피수가 명시되어 있지 않다면 프롬프트에 광고 카피를 5개 생성해달라는 문장을 추가하여 반환해주세요.
        }
    }"""
    copy_information_response = await chat_completion(user_message=number_check_prompt)
    copy_information = json.loads(copy_information_response.content)
    prompt = copy_information["prompt"]

    try:
        brand_information = await chat_completion(
            provider="google",
            user_message=f"""광고 카피 생성을 요청하는 프롬프트를 작성하고 있습니다. 프롬프트를 보고 인터넷에서 연관된 정보(광고주, 이벤트)등을 찾아 주세요. 광고 카피를 만들때 참고 자료로 활용할 것입니다. 정보가 없으면 없다고 해주세요 
프롬프트: {request}""",
            temperature=0,
            add_instruction="너는 뛰어난 검색 봇이야, 광고 카피를 작성하기 위한 프롬프트가 입력되면 광고 카피 생성을 위해 인터넷에서 연관된 정보를 찾아 주세요. 정보가 없으면 없다고 해주세요.",
            web_search=True,
        )
        prompt += f"\n\n 광고 카피 생성에 참고하기 위해 인터넷에서 찾아낸 정보: {brand_information.content}\n"
    except Exception as e:
        logger.exception(f"Error: {str(e)}")

    if url:
        try:
            url_content = await fetch_url_content(url, return_type="text")
            prompt += f"\n\n 광고 카피 만들때 참고할 수 있도록 광고하고자 하는 사이트의 텍스트들을 크롤링 하였습니다.\n 크롤링 내용: {url_content}"
        except Exception as e:
            logger.exception(f"Error: {str(e)}")
    result = ""
    try:
        advertiser = next((adv for adv in advertiser_to_model if adv in request), None)

        if advertiser:
            model_data = advertiser_to_model[advertiser]
            model = model_data.value[1]
            company_name = model_data.value[0]
            model_prompt = model_data.value[2]
            prompt += model_prompt
            result += "특화모델: \n" + copy_completion_prompt(prompt, model) + "\n\n"
        else:
            company_name = Model.DEFAULT.value[0]
            prompt += Model.DEFAULT.value[2]

        model = Model.DEFAULT.value[1]
        result += "일반모델: \n" + copy_completion_prompt(prompt, model) + "\n\n"

        logger.info(f"Company: {company_name} / Generated ad copy: {result}")

    except Exception as e:
        logger.exception(f"Error: {str(e)}")
        return str(e)

    return result


@log_core("adcopy_generation")
async def request_to_copy_llms(request: str, url: str = "") -> str:
    """
    Parameters:
    request (str): 광고 카피 생성 요청

    Returns:
    str: 생성된 광고 카피
    """
    number_check_prompt = f"""광고 카피 생성을 요청하는 프롬프트를 작성하고 있습니다. 만약 프롬프트에 요청하는 카피수가 명시되어 있으면 프롬프트를 그대로 반환해주고, 만약 카피수가 명시되어 있지 않다면 프롬프트에 광고 카피는 5개 생성해달라는 문장을 추가하여 반환해주세요.
프롬프트: {request}
        
"""
    number_check_prompt += """return JSON format:
    {
        {
            "prompt": "프롬프트",  # 만약 프롬프트에 요청하는 카피수가 명시되어 있으면 프롬프트를 그대로 반환해주고, 만약 카피수가 명시되어 있지 않다면 프롬프트에 광고 카피를 5개 생성해달라는 문장을 추가하여 반환해주세요.
        }
    }"""
    copy_information_response = await chat_completion(user_message=number_check_prompt)
    copy_information = json.loads(copy_information_response.content)
    prompt = copy_information["prompt"]

    try:
        brand_information = await chat_completion(
            provider="google",
            user_message=f"""광고 카피 생성을 요청하는 프롬프트를 작성하고 있습니다. 프롬프트를 보고 인터넷에서 연관된 정보(광고주, 이벤트)등을 찾아 주세요. 광고 카피를 만들때 참고 자료로 활용할 것입니다. 정보가 없으면 없다고 해주세요 
프롬프트: {request}""",
            temperature=0,
            add_instruction="너는 뛰어난 검색 봇이야, 광고 카피를 작성하기 위한 프롬프트가 입력되면 광고 카피 생성을 위해 인터넷에서 연관된 정보를 찾아 주세요. 정보가 없으면 없다고 해주세요.",
            web_search=True,
        )
        prompt += f"\n\n 광고 카피 생성에 참고하기 위해 인터넷에서 찾아낸 정보: {brand_information.content}\n"
    except Exception as e:
        logger.exception(f"Error: {str(e)}")

    if url:
        try:
            url_content = await fetch_url_content(url, return_type="text")
            prompt += f"\n\n 광고 카피 만들때 참고할 수 있도록 광고하고자 하는 사이트의 텍스트들을 크롤링 하였습니다.\n 크롤링 내용: {url_content}"
        except Exception as e:
            logger.exception(f"Error: {str(e)}")
    result = ""
    advertiser = next((adv for adv in advertiser_to_model if adv in request), None)

    if advertiser:
        model_data = advertiser_to_model[advertiser]
        model_prompt = model_data.value[2]
        prompt += model_prompt
    else:
        prompt += Model.DEFAULT.value[2]
    system_instruction = """너는 광고 카피 작성에 특화된 창의적인 광고 카피라이터야. 창의적이고 신선한 표현이 들어있는 광고 카피를 작성해줘"""
    try:
        response = await chat_completion(
            provider="google",
            user_message=prompt,
            temperature=1,
            add_instruction=system_instruction,
        )
        result += "구글모델: \n" + response.content + "\n\n"
    except Exception as e:
        logger.exception(f"Error: {str(e)}")
    try:
        anthropic_api_key = get_common_key()["ANTHROPIC_API_KEY"]
        anthropic_client = anthropic.Anthropic(api_key=anthropic_api_key)
        message = anthropic_client.messages.create(
            model="claude-3-5-sonnet-20240620",
            max_tokens=4000,
            temperature=1,
            system=system_instruction,
            messages=[{"role": "user", "content": [{"type": "text", "text": prompt}]}],
        )
        result += "확장모델: \n" + str(message.content[0].text) + "\n\n"

    except Exception as e:
        logger.exception(f"Error: {str(e)}")

    return result
