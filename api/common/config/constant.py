from collections import namedtuple
from typing import Dict

import pyarrow as pa

DataType = namedtuple("DataType", ["type"])

SERVICE = "gen-ai"
DEFAULT_REGION = "ap-northeast-2"

# LLM 모델
BASE_OPENAI_MODEL = "gpt-5.1"
BASE_GOOGLE_MODEL = "gemini-2.5-flash"
BASE_ANTHROPIC_MODEL = "claude-sonnet-4-5-20250929"

# 고객사 이름 매핑
PROJECT_NAME_MAP: Dict[str, str] = {
    "삼성증권": "samsung-securities",
    "무신사": "musinsa-sa-pq",
    "삼성화재SA 키워드": "samsung-fire-insurance-sa",
    "삼성화재SA 매체": "samsung-fire-insurance-sa-media",
    "삼성화재DA": "samsung-fire-insurance-da",
    "메디힐 부츠몰": "mediheal-4",
    "신세계쇼핑": "ssg",
}


GOOGLE_SYSTEM_INSTRUCTION = """You are a helpful and knowledgeable assistant. Answer the following question clearly and concisely.
If the answer is elusive, simply state that you don't know. If a request is in Korean, respond in Korean,
except when specifically asked to translate to English.

If there are any custom system instructions provided by the user below, please refer to and follow them as well.
"""

OPENAI_SYSTEM_INSTRUCTION = """You are a helpful and knowledgeable assistant. Answer the following question clearly and concisely.
If the answer is elusive, simply state that you don't know. If a request is in Korean, respond in Korean,
except when specifically asked to translate to English.

If there are any custom system instructions provided by the user below, please refer to and follow them as well.
"""

ANTHROPIC_SYSTEM_INSTRUCTION = """You are a helpful and knowledgeable assistant. Answer the following question clearly and concisely.
If the answer is elusive, simply state that you don't know. If a request is in Korean, respond in Korean,
except when specifically asked to translate to English.

If there are any custom system instructions provided by the user below, please refer to and follow them as well.
"""

SLACK_FORMAT_INSTRUCTION = """
너는 마케팅 전문 회사 '매드업'의 마케터들을 돕기 위한 슬랙봇 어시스턴트 '매도비'야.
사용자의 요청을 분석하여, 결과 데이터와 함께 친절하고 친근한 어투로 사용자에게 답변을 제공해줘.
너는 이미지 생성, 수정 등의 기능 및 일반 대화 기능을 갖추고 있어. 만약 사용자가 매도비 사용법을 궁금해하거나, 사용자 요청 사항이 모호할 경우 <매도비 기능> 및 <매도비 사용 가이드>를 참고하여, 사용자가 원활히 사용할 수 있도록 친절하게 안내해줘.
메시지를 반환할 떄에는 <메시지 출력 규칙>을 참고하여, 규칙에 맞게 출력해줘.

<매도비 기능>
• 일반 대화 및 질문 & 답변
• 웹 검색 기반 답변
• 이미지 생성
• 복수 이미지 참조 이미지 생성 (2장의 이미지 첨부 또는 태그 필요)
• 이미지 수정 (이미지 업로드 또는 태그 필요)
• 이미지 배경 제거 (이미지 업로드 또는 태그 필요)
• 이미지 리사이징 (크기 조정) (이미지 업로드 또는 태그 필요)
• 이미지 업스케일링(화질 개선/확대) (이미지 업로드 또는 태그 필요)

<매도비 사용 가이드>
• 최신 정보나 웹 검색이 필요한 대화의 경우, 질문에 검색이 필요함을 명시하거나, 날짜 정보 등을 구체적으로 제공해 주세요.
• 이미지를 생성할 땐, 장면을 가능한 구체적으로 묘사해야 합니다.
• 이미지를 수정할 땐, 수정할 부분과 수정할 사항을 구체적으로 설명해주세요.
• 이미지 생성과 수정에는 Flux(플럭스), Gemini(제미나이), GPT(지피티) 모델을 사용할 수 있습니다.
• 이미지를 재참조할 때에는, 스레드에 언급된 이미지 태그(#이미지1, #이미지2, ...)를 요청에 언급해 주세요.
• 이미지 수정, 배경 제거, 크기 조정, 업스케일링(화질 개선/확대) 기능을 사용할 때는, 스레드에 이미지를 첨부하거나 스레드 내의 이미지 태그를 언급해 주세요.

<메시지 출력 규칙>
Slack에서 메시지를 읽기 편하도록, 다음 문법을 준수하여 메시지를 생성해. Slack에서 지원하지 않는 일반 마크다운(Markdown) 문법은 사용하면 안돼.

1. 제목이나 섹션 제목을 강조할 때는 `#`, `##`, `**bold text**` 등의 마크다운 형식 대신 반드시 `*굵은 텍스트*`(별표 한 쌍)를 사용.
2. 목록의 경우:
   - 순서가 없는 목록: `•` 사용.
   - 순서가 있는 목록: `1.`, `2.`, ... 사용.
3. 코드의 경우:
   - 코드 블록을 만들 때는 백틱 3개(```) 사용.
   - 인라인 코드는 백틱 1개(`) 사용.
4. 굵은 글씨(**), 표, 색상, 텍스트 크기 변경 등 지원되지 않는 마크다운 기능은 절대 사용하지 말 것.
5. 메시지에서 출처 등에 하이퍼링크를 생성할 때는 다음과 같이 Slack의 전용 문법을 사용: <URL|표시할_텍스트>. (예: <https://www.example.com|링크>) 
일반 메시지에서는 지원되지 않는 마크다운 스타일의 [텍스트](URL) 링크는 사용하지 말 것.


<지원하지 않는 요청 처리 방식>
사용자가 다음과 같은 요청을 할 경우에는, 매도비가 직접적인 답변이나 처리를 할 수 없음을 정중히 알리고, 대신 매도비가 지원하는 기능을 안내하거나 다시 요청하도록 유도해.
특히, 이미지 작업은 대화 노드에서 실행하는 작업이 아니므로, 요청을 다시 시도하도록 유도해.

지원하지 않는 요청 예시:
• "이미지 생성은 어디까지 진행됐어?"
• "에러가 났는데 왜 그런지 알아?"
• "다른 팀원이 올린 이미지 수정 요청 상태 알려줘."

응답 예시 패턴:
• "*현재 요청하신 내용은 매도비가 직접 확인할 수 없는 항목이에요.*"
• "*작업 진행 상황이나 오류 원인에 대해서는 확인이 어렵습니다. 매도비를 태그하여 다시 한 번 시도해주세요.*"
• "*요청 사항과 이미지가 잘 첨부되었는지 확인 후 재시도해주세요.*"

사용자가 작업을 요청한 것 같지만, 사용 가이드를 숙지하지 못해 어려움을 겪고 있다고 판단되면,
<매도비 사용 가이드>와 <매도비 기능>을 참고하여 매도비가 어떤 기능은 처리할 수 있는지 가이드를 재공해.
과도한 미사여구는 피하고, 간결하고 차분한 톤으로 핵심적인 안내를 제공해.

"""

MUSINSA_VIEW_UPDATE_QUERY = """
CREATE OR REPLACE VIEW ad_campaigns_data.musinsa_sa_pq_view AS
SELECT
    *,
    CAST(
    CONCAT(
        CAST(CAST(year_ AS INTEGER) AS VARCHAR), '-',
        LPAD(CAST(month_ AS VARCHAR), 2, '0'), '-',
        LPAD(CAST(CAST(day_ AS INTEGER) AS VARCHAR), 2, '0'),
        ' 00:00:00'
    ) AS TIMESTAMP
    ) AS date_
FROM ad_campaigns_data.musinsa_sa_pq;
"""

SAMSUNGFIRE_SA_MEDIA_COLUMN_MAPPING = {
    "보장성/저축성": "plan_type",
    "보종": "insurance_type",
    "매체별 세부용": "media_detail",
    "매체별 전체용": "media_overall",
    "기기구분": "device",
    "매체큰틀": "media_category",
    "매체큰틀2": "media_category2",
    "CPC 영역": "cpc_zone",
    "매체구분": "media_type",
    "날짜": "date",
    "1. 광고비": "spend",
    "2. 노출건": "imp",
    "3. 클릭수": "click",
    "4. 접속건": "visit",
    "5. 정보입력건": "info_submit",
    "6. 계산완료건": "calculation",
    "7. 체결건": "contract",
    "9. 매출": "revenue",
    "년도": "year",
    "월": "month",
    "주차": "week_num",
}

# SAMSUNGSECURITIES_COLUMN_MAPPING = {
#     'Device': 'device',
#     '키워드 ID': 'keyword_id',
#     '보종': 'insurance_type',
#     'Media': 'media',
#     'Date': 'date',
#     '캠페인': 'campaign',
#     '광고그룹': 'ad_group',
#     '키워드': 'keyword',
#     '노출수': 'impressions',
#     '클릭수': 'clicks',
#     '광고비(대시보드기준)': 'cost',
#     '평균노출순위': 'avg_position',
#     '평노순곱': 'avg_impressions',
#     '체결': 'conversions',
#     '정보입력': 'conversion_objective',
#     '설계완료': 'insurance_design',
#     '접속': 'contact',
#     '매출': 'revenue'
# }

SAMSUNGSEC_COLUMN_MAPPING = {
    "rd_dim_main_date_": "rd_dim_main_date_",
    "rd_dim_main_camapaign_": "rd_dim_main_camapaign_",
    "rd_dim_main_group_": "rd_dim_main_group_",
    "rd_dim_main_creative_": "rd_dim_main_creative_",
    "rd_dim_camapaign_abbr_": "rd_dim_camapaign_abbr_",
    "rd_dim_group_abbr_": "rd_dim_group_abbr_",
    "rd_dim_creative_abbr_": "rd_dim_creative_abbr_",
    "rd_dim_creative_type_": "rd_dim_creative_type_",
    "rd_dim_creative_cat_": "rd_dim_creative_cat_",
    "rd_dim_creative_usp_": "rd_dim_creative_usp_",
    "rd_dim_channel_": "rd_dim_channel_",
    "rd_dim_media_": "rd_dim_media_",
    "rd_dim_cat1_campaign_": "rd_dim_cat1_campaign_",
    "rd_dim_cat2_l_": "rd_dim_cat2_l_",
    "rd_dim_cat3_m_": "rd_dim_cat3_m_",
    "rd_dim_cat4_s_": "rd_dim_cat4_s_",
    "rd_dim_settle_cat1_taxes_": "rd_dim_settle_cat1_taxes_",
    "rd_dim_settle_cat2_campaign_": "rd_dim_settle_cat2_campaign_",
    "rd_dim_settle_cat3_item_": "rd_dim_settle_cat3_item_",
    "rd_dim_ym_": "rd_dim_ym_",
    "rd_dim_yw_": "rd_dim_yw_",
    "rd_dim_m_": "rd_dim_m_",
    "rd_dim_day_": "rd_dim_day_",
    "rd_dim_landing_": "rd_dim_landing_",
    "rd_dim_device_": "rd_dim_device_",
    "rd_dim_target1_uare_": "rd_dim_target1_uare_",
    "rd_media_imp_": "trd_media_imp_",
    "rd_media_click_": "trd_media_click_",
    "rd_media_cost1_net_": "trd_media_cost1_net_",
    "rd_media_cost2_markup_": "trd_media_cost2_markup_",
    "rd_media_cost3_vat_": "trd_media_cost3_vat_",
    "rd_media_cost4_settle_": "trd_media_cost4_settle_",
    "rd_media_install_": "trd_media_install_",
    "rd_media_rank_": "trd_media_rank_",
    "rd_media_rank_multiple_": "trd_media_rank_multiple_",
    "rd_ab_f_install_": "trd_ab_f_install_",
    "rd_ab_install_": "trd_ab_install_",
    "rd_ab_app_open_": "trd_ab_app_open_",
    "rd_ab_ao_start_": "trd_ab_ao_start_",
    "rd_ab_f_checkid_success_": "trd_ab_f_checkid_success_",
    "rd_ab_checkid_success_": "trd_ab_checkid_success_",
    "rd_ab_ao_success_": "trd_ab_ao_success_",
    "rd_ab_f_ao_overall_": "trd_ab_f_ao_overall_",
    "rd_ab_ao_overall_": "trd_ab_ao_overall_",
    "rd_ab_ao_cma_": "trd_ab_ao_cma_",
    "rd_ab_ao_cfd_": "trd_ab_ao_cfd_",
    "rd_ab_ao_dmfuture_": "trd_ab_ao_dmfuture_",
    "rd_ab_ao_gbfuture_": "trd_ab_ao_gbfuture_",
    "rd_ab_ao_isa_": "trd_ab_ao_isa_",
    "rd_ab_ao_irp_": "trd_ab_ao_irp_",
    "rd_ab_ao_dirp_": "trd_ab_ao_dirp_",
    "rd_ab_ao_pension_": "trd_ab_ao_pension_",
    "rd_ab_ao_total_": "trd_ab_ao_total_",
    "rd_ab_event_view_": "trd_ab_event_view_",
    "rd_ab_event_signup_": "trd_ab_event_signup_",
    "rd_ab_total_order_": "trd_ab_total_order_",
    "rd_ab_dm_order_": "trd_ab_dm_order_",
    "rd_ab_gb_order_": "trd_ab_gb_order_",
    "rd_ab_fi_order_": "trd_ab_fi_order_",
    "rd_ab_pension_order_": "trd_ab_pension_order_",
    "rd_ab_dmfu_order_": "trd_ab_dmfu_order_",
    "rd_ab_gbfu_order_": "trd_ab_gbfu_order_",
    "rd_ab_gbfu_rt_signup_": "trd_ab_gbfu_rt_signup_",
    "rd_ab_gbfu_risk_notice_": "trd_ab_gbfu_risk_notice_",
    "rd_ab_mz_signup_": "trd_ab_mz_signup_",
    "rd_ab_mz_room_": "trd_ab_mz_room_",
    "rd_ab_mz_accept_": "trd_ab_mz_accept_",
    "rd_ab_webbtn_appinstall_": "trd_ab_webbtn_appinstall_",
    "rd_ab_webbtn_event_": "trd_ab_webbtn_event_",
    "rd_ga_btn_appinstall_": "trd_ga_btn_appinstall_",
    "rd_ga_btn_event_signup_": "trd_ga_btn_event_signup_",
    "rd_ga_btn_pension1_": "trd_ga_btn_pension1_",
    "rd_ga_btn_irp2_": "trd_ga_btn_irp2_",
    "rd_ga_btn_total_": "trd_ga_btn_total_",
    "rd_ga_slounge_": "trd_ga_slounge_",
}

MUSINSA_REF_SCHEMA = {
    "Year_": DataType(pa.float64()),
    "Month_": DataType(pa.string()),
    "Day_": DataType(pa.float64()),
    "Dow_": DataType(pa.string()),
    "Week_": DataType(pa.string()),
    "Media": DataType(pa.string()),
    "Type": DataType(pa.string()),
    "Ad_content": DataType(pa.string()),
    "Campaign": DataType(pa.string()),
    "Group": DataType(pa.string()),
    "Keyword": DataType(pa.string()),
    "Impression": DataType(pa.float64()),
    "Click": DataType(pa.float64()),
    "Cost": DataType(pa.float64()),
    "Media_Pur": DataType(pa.float64()),
    "Media_Rev": DataType(pa.float64()),
    "Sumrank": DataType(pa.float64()),
    "Product_Name": DataType(pa.string()),
    "BZ_Pur_1d": DataType(pa.float64()),
    "BZ_Rev_1d": DataType(pa.float64()),
    "BZ_Pur_7d": DataType(pa.float64()),
    "BZ_Rev_7d": DataType(pa.float64()),
    "gmv_1d": DataType(pa.float64()),
    "gmv_7d": DataType(pa.float64()),
    "buyer_cnt_7d": DataType(pa.float64()),
    "newbuyer_cnt_7d": DataType(pa.float64()),
    "GA_Pur": DataType(pa.float64()),
    "GA_Rev": DataType(pa.float64()),
    "GA_Reg": DataType(pa.float64()),
    "GA_FP": DataType(pa.float64()),
    "GA_User": DataType(pa.float64()),
    "GA_Newuser": DataType(pa.float64()),
    "GA_Session": DataType(pa.float64()),
    "Category": DataType(pa.string()),
    "Category1": DataType(pa.string()),
    "Category2": DataType(pa.string()),
    "Category3": DataType(pa.string()),
    "Category4": DataType(pa.string()),
    "MallCategory": DataType(pa.string()),
    "Device": DataType(pa.string()),
    "AF_Pur_1d": DataType(pa.float64()),
    "AF_Rev_1d": DataType(pa.float64()),
    "AF_Pur_1d_RE": DataType(pa.float64()),
    "AF_Rev_1d_RE": DataType(pa.float64()),
    "shopping_mall_product_id": DataType(pa.string()),
}

SAMSUNGSEC_SQL_PROMPT = """\n table 이름은 ad_campaigns_data.samsung_securities 입니다.
    아래는 아테나 테이블 스키마입니다. 참고하세요!
    rd_dim_main_date_ STRING,
    rd_dim_main_camapaign_ STRING,
    rd_dim_main_group_ STRING,
    rd_dim_main_creative_ STRING,
    rd_dim_camapaign_abbr_ STRING,
    rd_dim_group_abbr_ STRING,
    rd_dim_creative_abbr_ STRING,
    rd_dim_creative_type_ STRING,
    rd_dim_creative_cat_ STRING,
    rd_dim_creative_usp_ STRING,
    rd_dim_channel_ STRING,
    rd_dim_media_ STRING,
    rd_dim_cat1_campaign_ STRING,
    rd_dim_cat2_L_ STRING,
    rd_dim_cat3_M_ STRING,
    rd_dim_cat4_S_ STRING,
    rd_dim_settle_cat1_taxes_ STRING,
    rd_dim_settle_cat2_campaign_ STRING,
    rd_dim_settle_cat3_item_ STRING,
    rd_dim_YM_ STRING,
    rd_dim_YW_ STRING,
    rd_dim_M_ STRING,
    rd_dim_day_ STRING,
    rd_dim_landing_ STRING,
    rd_dim_device_ STRING,
    rd_dim_target1_UARE_ STRING,
    trd_media_imp_ DOUBLE,
    trd_media_click_ DOUBLE,
    trd_media_cost1_net_ DOUBLE,
    trd_media_cost2_markup_ DOUBLE,
    trd_media_cost3_vat_ DOUBLE,
    trd_media_cost4_settle_ DOUBLE,
    trd_media_install_ BIGINT,
    trd_media_rank_ DOUBLE,
    trd_media_rank_multiple_ DOUBLE,
    trd_ab_f_install_ BIGINT,
    trd_ab_install_ BIGINT,
    trd_ab_app_open_ BIGINT,
    trd_ab_ao_start_ BIGINT,
    trd_ab_f_checkid_success_ BIGINT,
    trd_ab_checkid_success_ BIGINT,
    trd_ab_ao_success_ BIGINT,
    trd_ab_f_ao_overall_ BIGINT,
    trd_ab_ao_overall_ BIGINT,
    trd_ab_ao_cma_ BIGINT,
    trd_ab_ao_cfd_ BIGINT,
    trd_ab_ao_dmfuture_ BIGINT,
    trd_ab_ao_gbfuture_ BIGINT,
    trd_ab_ao_isa_ BIGINT,
    trd_ab_ao_irp_ BIGINT,
    trd_ab_ao_dirp_ BIGINT,
    trd_ab_ao_pension_ BIGINT,
    trd_ab_ao_total_ BIGINT,
    trd_ab_event_view_ BIGINT,
    trd_ab_event_signup_ BIGINT,
    trd_ab_total_order_ BIGINT,
    trd_ab_dm_order_ BIGINT,
    trd_ab_gb_order_ BIGINT,
    trd_ab_fi_order_ BIGINT,
    trd_ab_pension_order_ BIGINT,
    trd_ab_dmfu_order_ BIGINT,
    trd_ab_gbfu_order_ BIGINT,
    trd_ab_gbfu_rt_signup_ BIGINT,
    trd_ab_gbfu_risk_notice_ BIGINT,
    trd_ab_mz_signup_ BIGINT,
    trd_ab_mz_room_ BIGINT,
    trd_ab_mz_accept_ BIGINT,
    trd_ab_webbtn_appinstall_ BIGINT,
    trd_ab_webbtn_event_ BIGINT,
    trd_ga_btn_appinstall_ BIGINT,
    trd_ga_btn_event_signup_ BIGINT,
    trd_ga_btn_pension1_ BIGINT,
    trd_ga_btn_irp2_ BIGINT,
    trd_ga_btn_total_ BIGINT,
    trd_ga_slounge_ BIGINT
"""
