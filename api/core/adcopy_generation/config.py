from pathlib import Path

# Google Sheets Configuration
GSPREAD_KEY = "1BZW26nX99ivHeTJMVfePQ7eU6juxFa0WVXxE8-eGwdA"


# Response Format Schemas
COPY_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "generated_copies",
        "strict": True,
        "description": "광고 카피를 생성하는 함수입니다. 천재적인 광고 카피를 5개 생성해줘.",
        "schema": {
            "type": "object",
            "properties": {
                "copy1": {
                    "type": "string",
                    "description": "광고 카피 첫번째",
                },
                "copy2": {
                    "type": "string",
                    "description": "광고 카피 두번째",
                },
                "copy3": {
                    "type": "string",
                    "description": "광고 카피 세번째",
                },
                "copy4": {
                    "type": "string",
                    "description": "광고 카피 네번째",
                },
                "copy5": {
                    "type": "string",
                    "description": "광고 카피 다섯번째",
                },
            },
            "required": ["copy1", "copy2", "copy3", "copy4", "copy5"],
            "additionalProperties": False,
        },
    },
}

GUIDE_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "Creative_review",
        "strict": True,
        "description": "광고 소재를 심의하는 함수입니다. 금융 가이드에 맞게 광고 소재가 만들어졌는지 심의하고, 심의 결과와 개선 방향을 제공합니다.",
        "schema": {
            "type": "object",
            "properties": {
                "result": {
                    "type": "boolean",
                    "description": "적합하면 True, 부적합하면 False를 반환해줘",
                },
                "reason": {
                    "type": "string",
                    "description": "불통과면 이유를 설명해줘, 통과면 광고 문구가 심의 가이드라인에 부합하므로 적합합니다. 라고 출력해줘",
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

# File paths and directories
RESOURCES_DIR = Path("resources")
KEYS_DIR = RESOURCES_DIR / "keys"
