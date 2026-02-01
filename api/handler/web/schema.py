from enum import Enum

from pydantic import BaseModel, Field

from api.core.prompt.media_review import (
    google_demandgen_media_review_prompt,
    google_gdn_media_review_prompt,
    kakao_image_media_review_prompt,
    meta_media_review_prompt,
    naver_gfa_media_review_prompt,
    tiktok_image_media_review_prompt,
    toss_listbanner_media_review_prompt,
    toss_moment_media_review_prompt,
)


class MediaPrompt(Enum):
    """광고 매체별 심의 가이드라인 프롬프트"""

    META = meta_media_review_prompt
    GOOGLE_GDN = google_gdn_media_review_prompt
    GOOGLE_DEMANDGEN = google_demandgen_media_review_prompt
    TOSS_LISTBANNER = toss_listbanner_media_review_prompt
    TOSS_MOMENTBANNER = toss_moment_media_review_prompt
    KAKAO_IMAGE = kakao_image_media_review_prompt
    NAVER_GFA = naver_gfa_media_review_prompt
    TIKTOK_IMAGE = tiktok_image_media_review_prompt


class MediaGoodAdCopyModel(BaseModel):
    campaign: str = Field(...)
    media: str = Field(...)
    adCopy: str = Field(...)


class MediaBadAdCopyModel(BaseModel):
    campaign: str = Field(...)
    media: str = Field(...)
    adCopy: str = Field(...)
    reason: str = Field(...)


class AdcopyDeleteModel(BaseModel):
    campaign: str = Field(...)
    media: str = Field(...)
    adCopy: str = Field(...)
