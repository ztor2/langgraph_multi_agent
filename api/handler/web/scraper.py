import re
from collections import Counter
from typing import Dict, List

import requests
from fastapi import APIRouter

from api.common.util.hashed_scraper import get_scheduler_data
from api.common.util.logger import setup_logger
from api.core.provider.chat import chat_completion

logger = setup_logger(__name__)

router = APIRouter()


def extract_words(text: str) -> List[str]:
    """
    Extract Korean words with length >= 2 from the given text.

    Args:
        text (str): Input text to extract words from

    Returns:
        List[str]: List of extracted Korean words
    """
    words = re.findall(r"[가-힣]{2,}", text)
    return words


def get_wordcloud_data() -> Dict:
    """
    Generate word cloud data from news articles.

    Returns:
        Dict: Dictionary containing word cloud data or error message
    """
    API_KEY = "eb451be4e1ba0cf99f875a267a42239a"
    SCHEDULE_RESULT_ID = "73614107"
    API_URL = "http://api.hashscraper.com/api/get_results"

    try:
        headers = {"Content-Type": "application/json; version=2"}

        data = {"api_key": API_KEY, "schedule_result_id": SCHEDULE_RESULT_ID, "page": "1"}

        response = requests.post(API_URL, headers=headers, json=data)
        news = response.json()["data"]

        # Combine all article texts
        all_text = " ".join([content["본문"] for content in news])

        # Define stop words
        stop_words = {
            "것",
            "등",
            "말",
            "수",
            "내",
            "더",
            "임",
            "타",
            "등등",
            "전",
            "후",
            "오늘",
            "뉴스",
            "기자",
            "니다",
            "여러분",
            "이번",
            "지난",
            "하다",
            "있다",
            "되다",
            "이다",
            "에서",
            "으로",
            "하고",
            "하며",
            "하면",
            "에게",
            "이런",
            "저런",
            "그런",
            "있는",
            "그것",
            "또는",
            "그래",
            "까지",
            "이제",
            "하지",
            "그리",
            "그냥",
            "다른",
            "같은",
            "때문",
            "그때",
            "이렇",
            "저렇",
            "뿐만",
            "아직",
            "매우",
            "정말",
            "가장",
            "다시",
            "언제",
            "아니",
        }

        words = extract_words(all_text)
        filtered_words = [word for word in words if word not in stop_words]
        word_count = Counter(filtered_words)
        top_words = word_count.most_common(50)

        max_count = max(count for _, count in top_words) if top_words else 1

        wordcloud_data = [{"text": word, "value": int((count / max_count) * 100)} for word, count in top_words]

        return {"wordcloud_data": wordcloud_data}
    except Exception as e:
        logger.exception(e)
        return {"error": str(e)}


def get_scraper_data() -> Dict:
    """
    Retrieve and format scraper data.

    Returns:
        Dict: Dictionary containing scraped news data or error message
    """
    # SCHEDULE_RESULT_ID = '77530878'
    SCHEDULE_RESULT_ID = "77821607"  # 연말정산

    try:
        scraper_titles = []
        scraper_urls = []
        scraper_dates = []
        scraper_contents = []

        response = get_scheduler_data(SCHEDULE_RESULT_ID)
        scraper_datas = response["data"]
        scraper_datas = scraper_datas[:10]

        for scraper_data in scraper_datas:
            scraper_titles.append(scraper_data["제목"])
            scraper_urls.append(scraper_data["뉴스 URL"])
            scraper_dates.append(scraper_data["작성일자"])
            scraper_contents.append(scraper_data["본문"])

        return {
            "scraper_titles": scraper_titles,
            "scraper_urls": scraper_urls,
            "scraper_dates": scraper_dates,
            "scraper_contents": scraper_contents,
        }
    except Exception as e:
        logger.exception(e)
        return {"error": str(e)}


async def get_competitor_data() -> Dict:
    """
    Retrieve and format scraper data.

    Returns:
        Dict: Dictionary containing scraped news data or error message
    """
    SCHEDULE_RESULT_IDS = {
        "DB손해": "76074923",
        "KB손해": "76074924",
        "메리츠화재": "76075032",
        "카카오손해보험": "76075180",
    }

    scraper_companies = []
    scraper_titles = []
    scraper_urls = []
    scraper_dates = []
    scraper_contents = []
    try:
        for company, schedule_result_id in SCHEDULE_RESULT_IDS.items():
            response = get_scheduler_data(schedule_result_id)
            scraper_datas = response["data"]

            for scraper_data in scraper_datas:
                scraper_companies.append(company)
                scraper_titles.append(scraper_data["제목"])
                scraper_urls.append(scraper_data["게시물 URL"])
                scraper_dates.append(scraper_data["작성일자"])
                scraper_contents.append(scraper_data["본문"])

        prompt_data = ""
        # Example using tuples
        for company, title, content in zip(scraper_companies, scraper_titles, scraper_contents):
            prompt_data += f"경쟁사: {company}, 제목: {title}, 본문: {content}\n"

        analysis_prompt = f"{prompt_data}, 위에는는 삼성화재의 경쟁사들의 최근 정보들을 크롤링한 데이터야, 위에 데이터를 참고해서 각 경쟁사별로 최근 마케팅 전략을 분석해줘\n"

        analysis = await chat_completion(user_message=analysis_prompt)
        analysis = analysis.content.strip('"').strip("```").strip("\n")

        return {
            "scraper_data": {
                "scraper_companies": scraper_companies[::15],
                "scraper_titles": scraper_titles[::15],
                "scraper_urls": scraper_urls[::15],
                "scraper_dates": scraper_dates[::15],
                "scraper_contents": scraper_contents[::15],
            },
            "analysis": analysis,
            # "reaction": reaction
        }
    except Exception as e:
        logger.exception(e)
        return {"error": str(e)}
