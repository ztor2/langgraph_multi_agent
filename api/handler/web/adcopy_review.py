import json
from typing import Dict, TypedDict

import pandas as pd

from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.common.util.spreadsheet import get_worksheet
from api.core.provider.chat import chat_completion

logger = setup_logger(__name__)

GSPREAD_KEY = "1BZW26nX99ivHeTJMVfePQ7eU6juxFa0WVXxE8-eGwdA"


class ReviewResult(TypedDict):
    """광고 심의 결과를 담는 타입"""

    result: bool  # 심의 통과 여부
    reason: str  # 심의 결과 사유
    alternative: str  # 대체 문구 제안


def create_review_prompt(text_input: str, media_guideline: str, media_example: str | None = None) -> str:
    """광고 심의를 위한 프롬프트를 생성한다."""
    if not text_input or not text_input.strip():
        raise ValueError("광고 문구는 비어있을 수 없습니다.")

    prompt = f"""아래 triple backticks 안에 있는 문장은 광고 문구입니다. 매체의 광고 심의 가이드라인과 적용 예시를 참고하여 다음 단계를 진행해주세요.

1단계: 광고 문구가 심의 가이드라인에 부합하는지 확인해주세요.

2단계: 광고 문구가 심의 가이드라인에 부합한 사유를 이야기해줘

3단계: 광고 문구를 심의 가이드라인에 맞게 수정해주세요.

광고 문구:
'''{text_input}'''

--------------------------------------
광고 심의 가이드라인:
{media_guideline}

"""
    if media_example:
        prompt += f"""
--------------------------------------
광고 문구 예시:
{media_example}
"""
    return prompt


def get_response_format() -> Dict:
    """ChatGPT 응답 포맷을 정의한다."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "Creative_media_review",
            "strict": True,
            "description": "광고 소재를 심의하는 함수입니다. 광고 매체의 심의 가이드라인에 맞게 광고 소재가 만들어졌는지 심의하고, 심의 결과와 개선 방향을 제공합니다.",
            "schema": {
                "type": "object",
                "properties": {
                    "result": {
                        "type": "boolean",
                        "description": "적합하면 True, 부적합하면 False를 반환해줘",
                    },
                    "reason": {
                        "type": "string",
                        "description": "불통과면 이유를 설명해줘, 통과면 광고 문구가 광고 매체의 심의 가이드라인에 부합하므로 적합합니다. 라고 출력해줘",
                    },
                    "alternative": {
                        "type": "string",
                        "description": "불통과면 통과할 수 있게 광고 문구를 수정해줘, 통과면 광고 문구가 심의 가이드라인에 부합하므로 적합합니다. 라고 출력해줘",
                    },
                },
                "required": ["result", "reason", "alternative"],
                "additionalProperties": False,
            },
        },
    }


async def review_content(
    text_input: str, media_guideline: str, media_review_example_prompt: str | None = None
) -> ReviewResult:
    """광고 문구를 주어진 가이드라인으로 심의한다."""
    try:
        prompt = create_review_prompt(text_input, media_guideline, media_review_example_prompt)
        response = await chat_completion(user_message=prompt, structured_output=get_response_format())
        return response
    except json.JSONDecodeError:
        raise ServerError("응답을 파싱하는데 실패했습니다.")
    except Exception as e:
        raise ServerError(f"광고 심의 중 오류가 발생했습니다: {e}")


async def get_media_review_histories(campaign: str, medias: list[str]) -> dict:
    """특정 광고주와 매체에 대한 광고 심의 이력을 조회한다.

    Args:
        campaign (str): 광고주명
        media (str): 매체명 (meta, google_gdn 등)

    Returns:
        dict: 심의 통과/실패 광고 문구 목록
            - good_copies: 심의 통과 광고 문구 목록
            - bad_copies: 심의 실패 광고 문구와 실패 사유 목록

    Raises:
        Exception: 데이터 조회 중 오류 발생 시
    """

    try:
        result = {}
        worksheet = get_worksheet(spreadsheet_key=GSPREAD_KEY, worksheet_name=f"{campaign}_매체가이드")
        df = pd.DataFrame(worksheet.get_all_records())
        if df.empty:
            return {"good_copies": [], "bad_copies": []}
        for media in medias:
            media_lower = media.lower()
            good_copy_column = f"{media_lower}_good_adcopy"
            bad_copy_column = f"{media_lower}_bad_adcopy"
            bad_copy_reason_column = f"{media_lower}_bad_adcopy_reason"

            good_df = df[df[good_copy_column].notna() & (df[good_copy_column] != "")]
            good_copies = good_df[good_copy_column].tolist()

            bad_df = df[df[bad_copy_column].notna() & (df[bad_copy_column] != "")]
            bad_copies = bad_df[bad_copy_column].tolist()
            bad_reasons = bad_df[bad_copy_reason_column].tolist()

            result[media] = {
                "good_copies": [{"text": copy} for copy in good_copies],
                "bad_copies": [{"text": copy, "reason": reason} for copy, reason in zip(bad_copies, bad_reasons)],
            }
        return result

    except Exception as e:
        logger.exception(e)
        raise ServerError(f"광고 심의 이력 조회 중 오류가 발생했습니다: {e}")
