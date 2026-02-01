import datetime
import glob
import os
import time
from decimal import ROUND_HALF_UP, Decimal

import boto3
import gspread
import pandas as pd
from google.oauth2.service_account import Credentials

from api.common.config.constant import DEFAULT_REGION
from api.common.config.setting import get_google_auth_key
from api.common.util.logger import setup_logger
from api.common.util.spreadsheet import read_worksheet

logger = setup_logger(__name__)


def load_d4_price():
    """구글 시트에서 보종별 단가 정보 로드"""
    spreadsheet_key = "1f05Phmm-GTNktVjYAhxjFpklrkXeMjXczHHUuYL_XkA"
    worksheet_name = "보종별단가"

    try:
        _info = get_google_auth_key()
        credentials = Credentials.from_service_account_info(
            _info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        gc = gspread.Client(credentials)
        sheet = gc.open_by_key(spreadsheet_key)
        worksheet = sheet.worksheet(worksheet_name)
        data = worksheet.get_all_values()

        # A2 셀에서 단가 기준월 정보 추출 (예: '25.11월' -> '2025년 11월')
        d4_price_period = None
        if len(data) > 1 and len(data[1]) > 0:
            cell_a2 = str(data[1][0]).strip()
            try:
                if cell_a2 and "." in cell_a2:
                    parts = cell_a2.replace("월", "").split(".")
                    if len(parts) == 2:
                        year_short = parts[0].strip()
                        month = parts[1].strip()
                        year_full = f"20{year_short}"
                        d4_price_period = f"{year_full}년 {month}월"
            except Exception as e:
                logger.warning(f"단가 기준월 파싱 실패 (A2={cell_a2}): {str(e)}")

        headers = data[0][1:]  # 1행, 1열 제외
        prices = data[1][1:]  # 2행, 1열 제외

        # 딕셔너리 생성
        price_dict = {}
        for key, price in zip(headers, prices):
            if key and price:  # 빈 키 또는 빈 값 제외
                try:
                    price_str = str(price).replace(",", "").strip()
                    if price_str:  # 빈 문자열 체크
                        price_dict[key] = float(price_str)
                except (ValueError, TypeError) as e:
                    logger.error(f"단가 변환 실패: {key}={price}, 오류: {str(e)}")
                    raise ValueError(f"단가 변환 실패: {key}={price}, 오류: {str(e)}")

        if not price_dict:
            raise ValueError("유효한 보종 단가 정보를 찾을 수 없습니다")

        logger.info(f"{len(price_dict)}개 보종 단가 로드 완료 (기준월: {d4_price_period})")
        return price_dict, d4_price_period

    except Exception as e:
        logger.error(f"보종 단가 로드 실패: {str(e)}")
        raise


class DB:
    ATHENA_DB = "dc_solution"
    ATHENA_QUERY_PATH = "s3://dct-athena-query-results/samsungfire/"


class Path:
    DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    PROMPTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt")
    ATHENA_LOCAL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "athena")
    D4_DROPBOX_PATH = f"/광고사업부/4. 광고주/삼성화재SA/2. 리포트/★RD_작업/★D4_RD_작업/★3_삼성화재SA_매체&실적 머징/STEP_2) 삼성화재SA_매체&실적 머징_"


class GSheets:
    SPREADSHEET_KEY = {
        "D1": "1ftrYFk3_T45wOsJwCxravwf70hmnLtir5WaYtDuzP4g",
        "D4": "1ftrYFk3_T45wOsJwCxravwf70hmnLtir5WaYtDuzP4g",
    }
    WORKSHEET_NAME = {"D1": "D1 리포트 설정", "D4": "D4 리포트 설정"}
    GSHEET_RENAME = {
        "D1_10": {
            "디바이스": "device",
            "키워드": "keyword",
            "키워드ID": "keyword_id",
            "매체": "media",
            "보종": "insurance",
            "리포트 타입": "report_type",
            "상태": "status",
        },
        "D1_15": {
            "디바이스": "device",
            "키워드": "keyword",
            "키워드ID": "keyword_id",
            "매체": "media",
            "보종": "insurance",
            "리포트 타입": "report_type",
            "상태": "status",
        },
    }
    COLUMNS = {
        "D1_10": ["report_type", "insurance", "device", "keyword", "keyword_id", "status"],
        "D1_15": ["report_type", "insurance", "device", "keyword", "keyword_id", "status"],
        "D4": ["report_type", "insurance", "media", "device", "keyword", "keyword_id", "status"],
    }


class Col:
    USECOL_RENAME = {
        "D4": {
            "일자": "date",  # USECOL_RENAME에 포함되지 않은 컬럼은 전처리 시 제외됨
            "보종_치환": "insurance",
            "기기": "device",
            "실적_매체구분": "category",
            "노출수": "imp",
            "클릭수": "click",
            "최종비용(마크업,VAT포함)": "spend",
            "정보입력": "info",
            "설계완료": "plan",
            "체결": "contract",
        },
        "D1_10": {
            "date": "date",  # auto_bid_customized
            "insurance": "insurance",
            "키워드": "keyword",
            "keyword_id": "keyword_id",
            "goal_rank": "goal_rank",
            "goal_bid": "goal_bid",
            "디바이스": "device",
        },
        "D1_15": {
            "date": "date",  # auto_bid_customized
            "insurance": "insurance",
            "키워드": "keyword",
            "keyword_id": "keyword_id",
            "cur_rank": "cur_rank",
            "cur_bid": "cur_bid",
            "디바이스": "device",
        },
    }

    REPLACE = {
        "D4": {
            "insurance": {
                "A.운전": "운전자",
                "A.실손": "실손",
                "A.치아": "치아",
                "A.주택": "주택화재",
                "A.사업장": "사업장화재",
                "A.암(신규)": "암",
                "A.착!easy암": "암",
                "A.자녀": "자녀",
                "A.오토바이운전자": "오토바이운전자",
                "A.건강Ⅰ": "건강",
                "A.건강Ⅱ(16~40세)": "건강",
                "A.S보험": "AI맞춤보장",
                "A.반려견": "펫",
                "A.반려묘": "반려묘",
                "A.S유병자간편": "스마트유병자간편",
                "A.주택화재플랜": "주택화재플랜",
                "G.해외여행": "해외여행",
                "G.유학": "해외유학",
                "G.골프": "골프",
                "G.지하철지연": "수도권지하철지연보험",
                "G.미니보험": "4계절보험",
                "G.365해외여행": "365해외여행보험",
            },
            "category": {
                "④네이버B2": "네이버_브랜드검색",
                "④카카오B2": "카카오_브랜드검색",
                "네이버_CPC": "네이버_리스팅검색",
                "네이버_CPC2": "네이버_리스팅검색",
                "네이버_CPC3": "네이버_리스팅검색",
                "네이버_CPC4": "네이버_리스팅검색",
                "네이버_CPC5": "네이버_리스팅검색",
                "네이버_서칭뷰": "네이버_서칭뷰",
                "파워컨텐츠": "네이버_파워컨텐츠",
                "⑧M네이버B2": "네이버_브랜드검색",
                "⑧M카카오B2": "카카오_브랜드검색",
                "M파워컨텐츠": "네이버_파워컨텐츠",
                "네이버_GFA": "네이버_GFA",
                "M_네이버_GFA밴드": "네이버_GFA",
                "M_네이버_GFA": "네이버_GFA",
                "구글_PMAX": "구글_PMAX",
                "M구글_PMAX": "구글_PMAX",
                "M네이버_CPC": "네이버_리스팅검색",
                "M네이버_CPC2": "네이버_리스팅검색",
                "M네이버_CPC3": "네이버_리스팅검색",
                "M네이버_CPC4": "네이버_리스팅검색",
                "M네이버_CPC5": "네이버_리스팅검색",
                "구글_CPC": "구글_리스팅검색",
                "구글_CPC2": "구글_리스팅검색",
                "M구글_CPC": "구글_리스팅검색",
                "M구글_CPC2": "구글_리스팅검색",
                "M다음_CPC3": "카카오_리스팅검색",
                "다음_CPC": "카카오_리스팅검색",
                "다음_CPC2": "카카오_리스팅검색",
                "다음_CPC3": "카카오_리스팅검색",
                "M다음_CPC": "카카오_리스팅검색",
                "M다음_CPC2": "카카오_리스팅검색",
                "M구글_CPC1": "구글_리스팅검색",
                "M네이버_신제품검색": "네이버_신제품검색",
                "⑫ZUMB": "ZUM_브랜드검색",
                "⑧M카카오B2A형": "카카오_브랜드검색",
                "⑫네이버B_a": "네이버_브랜드검색",
                "⑫카카오B_a": "카카오_브랜드검색",
                "⑬M네이버B_a": "네이버_브랜드검색",
                "⑫네이버B_이륜차": "네이버_브랜드검색",
                "⑬M네이버B_이륜차": "네이버_브랜드검색",
                "⑫네이버B_c": "네이버_브랜드검색",
                "⑫네이버B_b": "네이버_브랜드검색",
                "⑬M네이버B_b": "네이버_브랜드검색",
                "⑧M네이버B2A형": "네이버_브랜드검색",
                "⑬M카카오B": "카카오_브랜드검색",
                "④네이버B2A형": "네이버_브랜드검색",
                "④카카오B2A형": "카카오_브랜드검색",
                "⑫카카오B_b": "카카오_브랜드검색",
                "⑬M네이버B_c": "네이버_브랜드검색",
                "⑬M네이버B_d": "네이버_브랜드검색",
            },
        }
    }

    INCLUDE = {
        "D4": {
            "category": [
                "네이버_파워컨텐츠",
                "네이버_브랜드검색",
                "구글_PMAX",
                "카카오_리스팅검색",
                "네이버_서칭뷰",
                "구글_리스팅검색",
                "네이버_리스팅검색",
                "네이버_GFA",
                "네이버_신제품검색",
                "ZUM_브랜드검색",
                "카카오_브랜드검색",
            ],
            "insurance": [
                "운전자",
                "실손",
                "치아",
                "주택화재",
                "사업장화재",
                "암",
                "자녀",
                "오토바이운전자",
                "건강",
                "펫",
                "반려묘",
                "AI맞춤보장",
                "스마트유병자간편",
                "해외여행",
                "해외유학",
                "골프",
                "수도권지하철지연보험",
                "4계절보험",
                "365해외여행보험",
                "주택화재플랜",
            ],
        }
    }

    EXCLUDE = {}

    CUSTOM_PREP = {
        "D1_10": {"goal_rank": lambda x: 20 if 21 <= x <= 25 else x},
        "D1_15": {"cur_rank": lambda x: 20 if 21 <= x <= 25 else x},
    }

    INDEX_COL_BY_DEPTH = {
        "D4": {
            "insurance": ["insurance"],
            "category": ["insurance", "category"],
            "device": ["insurance", "category", "device"],
            "media": ["insurance", "category", "device", "media"],
        },
        "D1_10": {"keyword": ["insurance", "keyword", "keyword_id", "device"]},
        "D1_15": {"keyword": ["insurance", "keyword", "keyword_id", "device"]},
    }

    METRIC_COL = {
        "D4": ["imp", "click", "spend", "info", "plan", "contract"],
        "D1_10": ["goal_rank", "goal_bid"],
        "D1_15": ["cur_rank", "cur_bid"],
    }

    STAT_COL = {
        "D4": ["imp", "click", "spend", "info", "plan", "contract"],
        "D1_10": ["goal_rank", "goal_bid"],
        "D1_15": ["cur_rank", "cur_bid"],
    }

    REPORT_INTERVAL = {"D4": "daily", "D1_10": "daily", "D1_15": "daily"}

    D4_PRICE = None


class Metric:
    """
    DEPRECATED: util.py의 함수를 대신 사용:
        - get_d4_metric_formulas(d4_price)
        - get_d4_total_metric_formulas()
        - get_d1_10_metric_formulas()
        - get_d1_15_metric_formulas()
    """

    FORMULA = {
        "D4": {
            "diff_imp": lambda row: round(row["imp"] - row["pre_imp"]),
            "pct_diff_imp": lambda row: (
                Util.cround((Decimal(row["imp"]) - Decimal(row["pre_imp"])) / Decimal(row["pre_imp"]) * 100)
                if row["pre_imp"] != 0
                else None
            ),
            "diff_click": lambda row: round(row["click"] - row["pre_click"]),
            "pct_diff_click": lambda row: (
                Util.cround((Decimal(row["click"]) - Decimal(row["pre_click"])) / Decimal(row["pre_click"]) * 100)
                if row["pre_click"] != 0
                else None
            ),
            "diff_spend": lambda row: round(row["spend"] - row["pre_spend"]),
            "pct_diff_spend": lambda row: (
                Util.cround((Decimal(row["spend"]) - Decimal(row["pre_spend"])) / Decimal(row["pre_spend"]) * 100)
                if row["pre_spend"] != 0
                else None
            ),
            "diff_info": lambda row: round(row["info"] - row["pre_info"]),
            "pct_diff_info": lambda row: (
                Util.cround((Decimal(row["info"]) - Decimal(row["pre_info"])) / Decimal(row["pre_info"]) * 100)
                if row["pre_info"] != 0
                else None
            ),
            "diff_plan": lambda row: round(row["plan"] - row["pre_plan"]),
            "pct_diff_plan": lambda row: (
                Util.cround((Decimal(row["plan"]) - Decimal(row["pre_plan"])) / Decimal(row["pre_plan"]) * 100)
                if row["pre_plan"] != 0
                else None
            ),
            "diff_contract": lambda row: round(row["contract"] - row["pre_contract"]),
            "pct_diff_contract": lambda row: (
                Util.cround(
                    (Decimal(row["contract"]) - Decimal(row["pre_contract"])) / Decimal(row["pre_contract"]) * 100
                )
                if row["pre_contract"] != 0
                else None
            ),
            "diff_revenue": lambda row: round(
                (row["contract"] * Col.D4_PRICE[row["insurance"]])
                - (row["pre_contract"] * Col.D4_PRICE[row["insurance"]])
            ),
            "pct_diff_revenue": lambda row: (
                Util.cround(
                    (
                        (row["contract"] * Col.D4_PRICE[row["insurance"]])
                        - (row["pre_contract"] * Col.D4_PRICE[row["insurance"]])
                    )
                    / (row["pre_contract"] * Col.D4_PRICE[row["insurance"]])
                    * 100
                )
                if row["pre_contract"] != 0
                else None
            ),
            "diff_ctr": lambda row: (
                Util.cround((row["click"] / row["imp"] * 100) - (row["pre_click"] / row["pre_imp"] * 100))
                if row["pre_imp"] > 0 and row["imp"] > 0
                else None
            ),
            "diff_cpm": lambda row: (
                Util.cround((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                if row["pre_imp"] > 0 and row["imp"] > 0
                else None
            ),
            "pct_diff_cpm": lambda row: (
                Util.cround(
                    ((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                    / (row["pre_spend"] / row["pre_imp"] * 1000)
                    * 100
                )
                if row["pre_imp"] > 0 and row["imp"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "diff_cpc": lambda row: (
                Util.cround((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                if row["pre_click"] > 0 and row["click"] > 0
                else None
            ),
            "pct_diff_cpc": lambda row: (
                Util.cround(
                    ((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                    / (row["pre_spend"] / row["pre_click"])
                    * 100
                )
                if row["pre_click"] > 0 and row["click"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "diff_cpa": lambda row: (
                Util.cround((row["spend"] / row["plan"]) - (row["pre_spend"] / row["pre_plan"]))
                if row["pre_plan"] > 0 and row["plan"] > 0
                else None
            ),
            "pct_diff_cpa": lambda row: (
                Util.cround(
                    ((row["spend"] / row["plan"]) - (row["pre_spend"] / row["pre_plan"]))
                    / (row["pre_spend"] / row["pre_plan"])
                    * 100
                )
                if row["pre_plan"] > 0 and row["plan"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "diff_cps": lambda row: (
                Util.cround((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                if row["pre_contract"] > 0 and row["contract"] > 0
                else None
            ),
            "pct_diff_cps": lambda row: (
                Util.cround(
                    ((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                    / (row["pre_spend"] / row["pre_contract"])
                    * 100
                )
                if row["pre_contract"] > 0 and row["contract"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "diff_plan_cvr": lambda row: (
                Util.cround((row["plan"] / row["info"] * 100) - (row["pre_plan"] / row["pre_info"] * 100))
                if row["info"] > 0 and row["pre_info"] > 0
                else None
            ),
            "diff_contract_cvr": lambda row: (
                Util.cround((row["contract"] / row["plan"] * 100) - (row["pre_contract"] / row["pre_plan"] * 100))
                if row["plan"] > 0 and row["pre_plan"] > 0
                else None
            ),
            "diff_roas": lambda row: (
                Util.cround(
                    ((row["contract"] * Col.D4_PRICE[row["insurance"]] / row["spend"]) * 100)
                    - ((row["pre_contract"] * Col.D4_PRICE[row["insurance"]] / row["pre_spend"]) * 100)
                )
                if row["pre_spend"] > 0 and row["spend"] > 0
                else None
            ),
        },
        "D4_TOTAL": {
            "diff_imp": lambda row: round(row["imp"] - row["pre_imp"]),
            "pct_diff_imp": lambda row: (
                Util.cround((Decimal(row["imp"]) - Decimal(row["pre_imp"])) / Decimal(row["pre_imp"]) * 100)
                if row["pre_imp"] != 0
                else None
            ),
            "diff_click": lambda row: round(row["click"] - row["pre_click"]),
            "pct_diff_click": lambda row: (
                Util.cround((Decimal(row["click"]) - Decimal(row["pre_click"])) / Decimal(row["pre_click"]) * 100)
                if row["pre_click"] != 0
                else None
            ),
            "diff_spend": lambda row: round(row["spend"] - row["pre_spend"]),
            "pct_diff_spend": lambda row: (
                Util.cround((Decimal(row["spend"]) - Decimal(row["pre_spend"])) / Decimal(row["pre_spend"]) * 100)
                if row["pre_spend"] != 0
                else None
            ),
            "diff_contract": lambda row: round(row["contract"] - row["pre_contract"]),
            "pct_diff_contract": lambda row: (
                Util.cround(
                    (Decimal(row["contract"]) - Decimal(row["pre_contract"])) / Decimal(row["pre_contract"]) * 100
                )
                if row["pre_contract"] != 0
                else None
            ),
            "diff_revenue": lambda row: round(row["revenue"] - row["pre_revenue"]),
            "pct_diff_revenue": lambda row: (
                Util.cround((Decimal(row["revenue"]) - Decimal(row["pre_revenue"])) / Decimal(row["pre_revenue"]) * 100)
                if row["pre_revenue"] != 0
                else None
            ),
            "cpm": lambda row: (
                Util.cround((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                if row["pre_imp"] > 0 and row["imp"] > 0
                else None
            ),
            "pct_cpm": lambda row: (
                Util.cround(
                    ((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                    / (row["pre_spend"] / row["pre_imp"] * 1000)
                    * 100
                )
                if row["pre_imp"] > 0 and row["imp"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "cpc": lambda row: (
                Util.cround((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                if row["pre_click"] > 0 and row["click"] > 0
                else None
            ),
            "pct_cpc": lambda row: (
                Util.cround(
                    ((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                    / (row["pre_spend"] / row["pre_click"])
                    * 100
                )
                if row["pre_click"] > 0 and row["click"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "cps": lambda row: (
                Util.cround((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                if row["pre_contract"] > 0 and row["contract"] > 0
                else None
            ),
            "pct_cps": lambda row: (
                Util.cround(
                    ((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                    / (row["pre_spend"] / row["pre_contract"])
                    * 100
                )
                if row["pre_contract"] > 0 and row["contract"] > 0 and row["pre_spend"] > 0
                else None
            ),
            "roas": lambda row: (
                Util.cround(((row["revenue"] / row["spend"]) * 100) - ((row["pre_revenue"] / row["pre_spend"]) * 100))
                if row["pre_spend"] > 0 and row["spend"] > 0
                else None
            ),
        },
        "D1_10": {
            "diff_goal_rank": lambda row: round(row["goal_rank"] - row["pre_goal_rank"]),
            "diff_goal_bid": lambda row: round(row["goal_bid"] - row["pre_goal_bid"]),
        },
        "D1_15": {
            "diff_cur_rank": lambda row: round(row["cur_rank"] - row["pre_cur_rank"]),
            "diff_cur_bid": lambda row: round(row["cur_bid"] - row["pre_cur_bid"]),
        },
    }


class Util:
    @staticmethod
    def get_default_dates(report_date: str, report_name: str):
        date = datetime.datetime.strptime(report_date, "%Y-%m-%d")
        weekday = date.weekday()

        if report_name in {"D1_10", "D1_15"}:
            cur_start_date = date
            cur_end_date = date
            if weekday == 0:
                prev_start_date = cur_start_date - datetime.timedelta(days=3)
                prev_end_date = prev_start_date
            else:
                prev_start_date = cur_start_date - datetime.timedelta(days=1)
                prev_end_date = prev_start_date
            return cur_start_date, cur_end_date, prev_start_date, prev_end_date

        elif report_name == "D4":
            if weekday == 6:  # report_date = 일요일
                prev_start_date = date - datetime.timedelta(days=9)
                prev_end_date = date - datetime.timedelta(days=7)
                cur_start_date = date - datetime.timedelta(days=2)
                cur_end_date = date
            elif weekday in [1, 2, 3]:  # report_date = 화, 수, 목요일
                prev_start_date = date - datetime.timedelta(days=1)
                prev_end_date = date - datetime.timedelta(days=1)
                cur_start_date = date
                cur_end_date = date
            elif weekday == 0:  # report_date = 월요일
                prev_start_date = date - datetime.timedelta(days=7)
                prev_end_date = date - datetime.timedelta(days=7)
                cur_start_date = date
                cur_end_date = date
            return cur_start_date, cur_end_date, prev_start_date, prev_end_date

    @staticmethod
    def add_insurance_column(df, report_name: str, keyword_id_col: str):
        """
        RD에 보종명(insurance) 정보 추가
        """
        cols_rename = GSheets.GSHEET_RENAME[report_name]
        raw_sheet = read_worksheet(
            spreadsheet_key=GSheets.SPREADSHEET_KEY.get(report_name[:2]),
            worksheet_name=GSheets.WORKSHEET_NAME.get(report_name[:2]),
            as_dict=True,
        )
        raw = pd.DataFrame(raw_sheet)
        raw = raw.rename(columns=cols_rename)
        insurance_df = raw[["insurance", "keyword_id"]]

        df = df.rename(columns={keyword_id_col: "keyword_id"})
        df = df.merge(insurance_df, on="keyword_id", how="left")
        return df

    @staticmethod
    def fetch_athena(query: str, athena_db: str, athena_result_s3_path: str, local_path: str, paginate: bool = False):
        logger.info("fetch_athena() is processing..")

        remove_local_tmp = False  # 로컬에 저장한 쿼리 결과 파일 실행 후 삭제 옵션
        remove_s3_tmp = True  # s3에 저장한 쿼리 결과 파일 실행 후 삭제 옵션

        session = boto3.session.Session()
        athena_client = session.client(service_name="athena", region_name=DEFAULT_REGION)
        query_id = athena_client.start_query_execution(
            QueryString=query,
            QueryExecutionContext={"Database": athena_db},
            ResultConfiguration={"OutputLocation": athena_result_s3_path},
        )["QueryExecutionId"]
        result = athena_client.get_query_execution(QueryExecutionId=query_id)
        s3_result_path = result["QueryExecution"]["ResultConfiguration"]["OutputLocation"]

        try:
            while True:
                query_state = athena_client.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"][
                    "State"
                ]
                if query_state == "SUCCEEDED":
                    logger.info("Query succeeded ..")
                    break
                elif query_state in ["FAILED", "CANCELLED"]:
                    fail_reason = athena_client.get_query_execution(QueryExecutionId=query_id)["QueryExecution"][
                        "Status"
                    ].get("StateChangeReason", "Unknown reason")
                    logger.info(f"Query failed or was cancelled: {fail_reason}")
                logger.info("Query is still running ..")
                time.sleep(10)

            s3_bucket, s3_path = s3_result_path[5:].split("/", 1)
            logger.info(f"s3_bucket: {s3_bucket}, s3_path: {s3_path}")
            logger.info(f"local_path: {str(local_path)}")

            if not paginate:

                logger.info(f"converting query result to dataframe ..")
                s3 = boto3.client("s3")
                directory_path = os.path.dirname(local_path)
                for file in glob.glob(directory_path + "/*"):
                    os.remove(file)
                s3.download_file(s3_bucket, s3_path, local_path)

                if remove_local_tmp:
                    logger.info(f"removing local temporary files ..")
                    os.remove(local_path)
                if remove_s3_tmp:
                    logger.info(f"removing temporary files in s3 ..")
                    s3.delete_object(Bucket=s3_bucket, Key=s3_path)
                    s3.delete_object(Bucket=s3_bucket, Key=s3_path + ".metadata")
                logger.info(f"data has been successfully fetched from Athena.")

            elif paginate:
                results_paginator = athena_client.get_paginator("get_query_results")
                results_iter = results_paginator.paginate(
                    QueryExecutionId=query_id, PaginationConfig={"PageSize": 1000}
                )
                data_list = []
                for results_page in results_iter:
                    for row in results_page["ResultSet"]["Rows"]:
                        data_list.append(row["Data"])

                column_names = [x["VarCharValue"] for x in data_list[0]]

                results = []
                for datum in data_list[1:]:
                    results.append([x["VarCharValue"] if "VarCharValue" in x.keys() else "" for x in datum])

                df = pd.DataFrame(results, columns=column_names)
                df.to_csv(local_path, index=False)

            # s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{s3_path}"
        except Exception as e:
            logger.info(f"Error occurred in fetch_athena(): {str(e)}")

    @staticmethod
    def calculate_tool(df, metric_list):
        logger.info(f"\ncalculate_tool input:\n{df.head()}")
        for index, row in df.iterrows():
            for metric in metric_list:
                if metric in Metric.formula:
                    try:
                        df.at[index, metric] = Metric.formula[metric](row)
                    except Exception as e:
                        logger.error(f"Error calculating {metric} for row {index}: {e}")

        logger.info(f"\ncalculate_tool result:\n{df.head()}")
        return df

    @staticmethod
    def cround(n):
        if n is None:
            return None
        rounded = Decimal(n).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if rounded % 1 == 0:
            return int(rounded)
        return float(rounded)

    @staticmethod
    def get_prev_day_prefix(report_date, report_name):

        date_obj = datetime.datetime.strptime(report_date["rd_date"], "%Y-%m-%d")
        day_of_week = date_obj.weekday()
        logger.info(f"날짜 표현 계산: rd_date={report_date['rd_date']}, 요일={day_of_week}, report_name={report_name}")
        if report_name == "D4":
            if day_of_week == 6:  # 일요일
                return "전주 동기간"
            elif day_of_week == 0:  # 월요일
                return "전주 동요일"
            else:  # 화, 수, 목요일
                return "전일"
        elif report_name == "D1_10":
            if day_of_week == 0:  # 월요일
                return "전주 금요일"
            else:  # 화, 수, 목, 금요일
                return "전일"

        elif report_name == "D1_15":
            if day_of_week == 0:  # 월요일
                return "전주 금요일"
            else:  # 화, 수, 목, 금요일ㅌ
                cur_start = datetime.datetime.strptime(report_date.get("cur_start"), "%Y-%m-%d")
                pre_start = datetime.datetime.strptime(report_date.get("pre_start"), "%Y-%m-%d")

                if (cur_start - pre_start).days == 1:
                    return "전일"
                else:  # 공휴일로 인하여 비교일자-기준일자 간격이 1일 이상 차이날 경우
                    return "직전일"


Col.D4_PRICE, _ = load_d4_price()  # _ = d4_price_period
