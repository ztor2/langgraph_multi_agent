from typing import Dict

from fastapi import APIRouter

from api.handler.web.scraper import get_competitor_data, get_scraper_data, get_wordcloud_data

router = APIRouter()


@router.post("/get_wordcloud_data")
async def _post_wordcloud_data() -> Dict:

    return get_wordcloud_data()


@router.post("/get_scraper_data")
async def _post_scraper_data() -> Dict:

    return get_scraper_data()


@router.post("/get_competitor_data")
async def _post_competitor_data(owner_id: str) -> Dict:

    return get_competitor_data()
