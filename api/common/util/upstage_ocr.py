import requests

from api.common.config.setting import get_common_key


def get_text_from_file(filename):
    url = "https://api.upstage.ai/v1/document-ai/ocr"
    headers = {"Authorization": f"Bearer {get_common_key()['UPSTAGE_API_KEY']}"}
    files = {"document": open(filename, "rb")}
    response = requests.post(url, headers=headers, files=files)
    return response.json()["text"]


def get_text_from_binary(binary_data):
    url = "https://api.upstage.ai/v1/document-ai/ocr"
    headers = {"Authorization": f"Bearer {get_common_key()['UPSTAGE_API_KEY']}"}
    files = {"document": binary_data}
    response = requests.post(url, headers=headers, files=files)
    return response.json()["text"]


def get_ocr_response_from_binary(binary_data):
    url = "https://api.upstage.ai/v1/document-ai/ocr"
    headers = {"Authorization": f"Bearer {get_common_key()['UPSTAGE_API_KEY']}"}
    files = {"document": binary_data}
    response = requests.post(url, headers=headers, files=files)
    return response.json()
