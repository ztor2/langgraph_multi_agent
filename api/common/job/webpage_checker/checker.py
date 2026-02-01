from urllib.parse import urlparse, urlunparse

import gspread
import requests
from slack_sdk import WebClient

from api.common.config.setting import get_google_auth_key
from api.common.util.logger import setup_logger

logger = setup_logger(__name__)


ERROR_CHANNEL = "#url_정상호출체크"


def check_and_correct_scheme(url, default_scheme="http"):
    parsed_url = urlparse(url)
    if not parsed_url.scheme:
        corrected_url = parsed_url._replace(scheme=default_scheme)
    else:
        corrected_url = parsed_url
    final_url = urlunparse(corrected_url)
    return final_url


def check_website_status():
    from api.common.config.setting import get_config, get_slack_key

    # 운영 환경에서만 실행
    if get_config().ENVIRONMENT != "PROD":
        return

    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])

    gc = gspread.service_account_from_dict(get_google_auth_key())
    sheet = gc.open_by_key("1NCMjwdSr9-t9bgz78FyH_cgMN7Z5WLX7oJeAMkFXxzU")
    work_sheet = sheet.worksheet("website_check")
    urls = work_sheet.get_values()[1:]

    for url in urls:
        corrected_url = check_and_correct_scheme(url[0])
        try:
            response = requests.get(corrected_url)
            if response.status_code == 200:
                pass
            else:
                client.chat_postMessage(
                    channel=ERROR_CHANNEL,
                    text=f"{corrected_url} 에 문제가 발생하였습니다. 체크해주세요!",
                )
        except Exception as e:
            logger.exception(f"{corrected_url} 에 문제가 발생하였습니다. 체크해주세요! : {str(e)}")
            client.chat_postMessage(
                channel=ERROR_CHANNEL,
                text=f"{corrected_url} 에 문제가 발생하였습니다. 체크해주세요! : {str(e)}",
            )
