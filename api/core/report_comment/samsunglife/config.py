import datetime
import os
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import create_engine

from api.common.config.setting import get_db_samsunglife_key


class Path:
    DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    PROMPTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompt")
    DROPBOX_PATH = "/광고사업부/4. 광고주/삼성생명_2410/02_리포트"


class Col:
    USECOL_RENAME = {
        "일자": "date",
        "광고비 (vat+)": "spend",
        "노출": "imp",
        "클릭": "click",
        "청약완료": "contract_complete",
        "AD type": "ad_type",
        "매체": "media",
        "광고-USP": "ad_usp",
        "지면": "placement",
        "보종 구분": "ins_type",
        "보종 상세": "ins_detail",
        "내부_청약완료": "int_contract_complete",
        "월초": "month_spend",
    }

    INDEX_COL_SA = ["ins_detail"]
    INDEX_COL_BS = ["media", "ins_detail"]
    INDEX_COL_DA = ["media", "ins_detail"]
    INDEX_COL_DA_AD = ["ins_detail", "ad_usp"]
    INDEX_COL_JH = ["ins_type"]

    SQL_COL_SA = [
        "ins_detail",
        "spend",
        "month_spend",
        "int_contract_complete",
        "cpa",
        "diff_click",
        "pct_diff_click",
        "diff_spend",
        "pct_diff_spend",
        "diff_contract_complete",
        "pct_diff_contract_complete",
        "diff_contract_cvr",
        "diff_cpa",
        "pct_diff_cpa",
        "diff_ctr",
    ]
    SQL_COL_BS = [
        "media",
        "spend",
        "ins_detail",
        "int_contract_complete",
        "diff_contract_complete",
        "pct_diff_contract_complete",
        "diff_ctr",
    ]
    SQL_COL_DA = ["*"]
    SQL_COL_DA_ACC = ["media", "spend", "click", "ins_detail", "int_contract_complete"]
    SQL_COL_DA_AD = ["ins_detail", "ad_usp", "int_contract_complete"]
    SQL_COL_JH = ["ins_type", "int_contract_complete"]

    STAT_COL = ["spend", "imp", "click", "contract_complete", "int_contract_complete", "month_spend"]


class Metric:
    FORMULA_SA = {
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
        "diff_contract_complete": lambda row: round(row["int_contract_complete"] - row["pre_int_contract_complete"]),
        "pct_diff_contract_complete": lambda row: (
            Util.cround(
                (Decimal(row["int_contract_complete"]) - Decimal(row["pre_int_contract_complete"]))
                / Decimal(row["pre_int_contract_complete"])
                * 100
            )
            if row["pre_int_contract_complete"] != 0
            else None
        ),
        "diff_contract_cvr": lambda row: (
            Util.cround(
                (row["int_contract_complete"] / row["click"] * 100)
                - (row["pre_int_contract_complete"] / row["pre_click"] * 100)
            )
            if row["click"] > 0 and row["pre_click"] > 0
            else None
        ),
        "diff_ctr": lambda row: (
            Util.cround((row["click"] / row["imp"] * 100) - (row["pre_click"] / row["pre_imp"] * 100))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
        "cpa": lambda row: (
            Util.cround(row["spend"] / row["int_contract_complete"]) if row["int_contract_complete"] > 0 else None
        ),
        "diff_cpa": lambda row: (
            Util.cround(
                (row["spend"] / row["int_contract_complete"]) - (row["pre_spend"] / row["pre_int_contract_complete"])
            )
            if row["pre_int_contract_complete"] > 0 and row["int_contract_complete"] > 0
            else None
        ),
        "pct_diff_cpa": lambda row: (
            Util.cround(
                ((row["spend"] / row["int_contract_complete"]) - (row["pre_spend"] / row["pre_int_contract_complete"]))
                / (row["pre_spend"] / row["pre_int_contract_complete"])
                * 100
            )
            if row["pre_int_contract_complete"] > 0 and row["int_contract_complete"] > 0 and row["pre_spend"] > 0
            else None
        ),
    }

    FORMULA_BS = {
        "diff_contract_complete": lambda row: round(row["int_contract_complete"] - row["pre_int_contract_complete"]),
        "pct_diff_contract_complete": lambda row: (
            Util.cround(
                (Decimal(row["int_contract_complete"]) - Decimal(row["pre_int_contract_complete"]))
                / Decimal(row["pre_int_contract_complete"])
                * 100
            )
            if row["pre_int_contract_complete"] != 0
            else None
        ),
        "diff_ctr": lambda row: (
            Util.cround((row["click"] / row["imp"] * 100) - (row["pre_click"] / row["pre_imp"] * 100))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
    }

    FORMULA_DA = {
        "diff_contract_complete": lambda row: round(row["int_contract_complete"] - row["pre_int_contract_complete"]),
        "pct_diff_contract_complete": lambda row: (
            Util.cround(
                (Decimal(row["int_contract_complete"]) - Decimal(row["pre_int_contract_complete"]))
                / Decimal(row["pre_int_contract_complete"])
                * 100
            )
            if row["pre_int_contract_complete"] != 0
            else None
        ),
        "diff_contract_cvr": lambda row: (
            Util.cround(
                (row["int_contract_complete"] / row["click"] * 100)
                - (row["pre_int_contract_complete"] / row["pre_click"] * 100)
            )
            if row["click"] > 0 and row["pre_click"] > 0
            else None
        ),
        "diff_ctr": lambda row: (
            Util.cround((row["click"] / row["imp"] * 100) - (row["pre_click"] / row["pre_imp"] * 100))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
        "cpa": lambda row: (
            Util.cround(row["spend"] / row["int_contract_complete"]) if row["int_contract_complete"] > 0 else None
        ),
        "pct_diff_cpa": lambda row: (
            Util.cround(
                ((row["spend"] / row["int_contract_complete"]) - (row["pre_spend"] / row["pre_int_contract_complete"]))
                / (row["pre_spend"] / row["pre_int_contract_complete"])
                * 100
            )
            if row["pre_int_contract_complete"] > 0 and row["int_contract_complete"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "cvr": lambda row: Util.cround(row["int_contract_complete"] / row["click"] * 100) if row["click"] > 0 else None,
    }


class Util:
    @staticmethod
    def get_default_dates(report_date):
        date_obj = datetime.datetime.strptime(report_date, "%Y-%m-%d")
        weekday = date_obj.weekday()

        if weekday in [2, 3, 4]:  # 수, 목, 금요일
            cur_start_date = cur_end_date = date_obj - datetime.timedelta(days=1)
            pre_start_date = pre_end_date = date_obj - datetime.timedelta(days=2)
        elif weekday == 1:  # 화요일
            cur_start_date = cur_end_date = date_obj - datetime.timedelta(days=1)
            pre_start_date = pre_end_date = date_obj - datetime.timedelta(days=8)

        elif weekday == 0:  # 월요일
            cur_start_date = date_obj - datetime.timedelta(days=3)  # 금요일
            cur_end_date = date_obj - datetime.timedelta(days=1)  # 일요일

            pre_start_date = date_obj - datetime.timedelta(days=10)  # 전전 주 금요일
            pre_end_date = date_obj - datetime.timedelta(days=8)  # 전전 주 일요일
        else:
            raise HTTPException(status_code=500, detail="리포트 일자가 올바르지 않습니다.")

        return cur_start_date, cur_end_date, pre_start_date, pre_end_date

    @staticmethod
    def get_prev_day_prefix(report_date):
        """리포트 일자에 맞는 리포트 기준일 prefix 반환(예: 전일, 전주 동요일)"""

        date_obj = datetime.datetime.strptime(report_date, "%Y-%m-%d")
        cur_date = date_obj - datetime.timedelta(days=1)

        if cur_date.weekday() == 0:
            return "전주 동기간"
        elif cur_date.weekday() == 6:
            return "주말 동기간"
        else:
            return "전일"

    @staticmethod
    def get_cur_day_prefix(report_date):
        """리포트 일자에 맞는 리포트 기준일 prefix 반환(예: 전일, 전주 동요일)"""

        date_obj = datetime.datetime.strptime(report_date, "%Y-%m-%d")
        if date_obj.weekday() == 0:
            return "주말 간"
        else:
            return "전일"

    @staticmethod
    def cround(n):
        if n is None:
            return None
        rounded = Decimal(n).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if rounded % 1 == 0:
            return int(rounded)

        return float(rounded)

    @staticmethod
    def get_engine():
        db = get_db_samsunglife_key()
        user = db["DB_USER"]
        password = db["DB_PASSWORD"]
        host = db["DB_HOST"]
        port = db["DB_PORT"]
        name = db["DB_NAME"]
        db_uri = f"postgresql://{user}:{password}@{host}:{port}/{name}"
        return create_engine(db_uri)

    @staticmethod
    def get_sys_prompt(step):
        """각 tool 및 step에 해당하는 프롬프트 불러오기"""
        sys_prompt_path = os.path.join(Path.PROMPTS_PATH, f"{step}.txt")
        sys_prompt = open(sys_prompt_path, "r", encoding="utf-8").read()
        return sys_prompt

    @staticmethod
    def apply_formula(row, formula):
        """formula에서 사용되는 컬럼에 NULL 값이 있거나 계산 오류가 발생하면 None을 반환"""
        try:
            result = formula(row)
            return result
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return None
