from decimal import ROUND_HALF_UP, Decimal


def cround(n):
    """소수점 반올림"""
    if n is None:
        return None
    rounded = Decimal(n).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if rounded % 1 == 0:
        return int(rounded)
    return float(rounded)


def get_d4_metric_formulas(d4_price: dict) -> dict:
    """D4 리포트용 메트릭 반환"""
    return {
        "diff_imp": lambda row: round(row["imp"] - row["pre_imp"]),
        "pct_diff_imp": lambda row: (
            cround((Decimal(row["imp"]) - Decimal(row["pre_imp"])) / Decimal(row["pre_imp"]) * 100)
            if row["pre_imp"] != 0
            else None
        ),
        "diff_click": lambda row: round(row["click"] - row["pre_click"]),
        "pct_diff_click": lambda row: (
            cround((Decimal(row["click"]) - Decimal(row["pre_click"])) / Decimal(row["pre_click"]) * 100)
            if row["pre_click"] != 0
            else None
        ),
        "diff_spend": lambda row: round(row["spend"] - row["pre_spend"]),
        "pct_diff_spend": lambda row: (
            cround((Decimal(row["spend"]) - Decimal(row["pre_spend"])) / Decimal(row["pre_spend"]) * 100)
            if row["pre_spend"] != 0
            else None
        ),
        "diff_info": lambda row: round(row["info"] - row["pre_info"]),
        "pct_diff_info": lambda row: (
            cround((Decimal(row["info"]) - Decimal(row["pre_info"])) / Decimal(row["pre_info"]) * 100)
            if row["pre_info"] != 0
            else None
        ),
        "diff_plan": lambda row: round(row["plan"] - row["pre_plan"]),
        "pct_diff_plan": lambda row: (
            cround((Decimal(row["plan"]) - Decimal(row["pre_plan"])) / Decimal(row["pre_plan"]) * 100)
            if row["pre_plan"] != 0
            else None
        ),
        "diff_contract": lambda row: round(row["contract"] - row["pre_contract"]),
        "pct_diff_contract": lambda row: (
            cround((Decimal(row["contract"]) - Decimal(row["pre_contract"])) / Decimal(row["pre_contract"]) * 100)
            if row["pre_contract"] != 0
            else None
        ),
        "diff_revenue": lambda row: round(
            (row["contract"] * d4_price[row["insurance"]]) - (row["pre_contract"] * d4_price[row["insurance"]])
        ),
        "pct_diff_revenue": lambda row: (
            cround(
                ((row["contract"] * d4_price[row["insurance"]]) - (row["pre_contract"] * d4_price[row["insurance"]]))
                / (row["pre_contract"] * d4_price[row["insurance"]])
                * 100
            )
            if row["pre_contract"] != 0
            else None
        ),
        "diff_ctr": lambda row: (
            cround((row["click"] / row["imp"] * 100) - (row["pre_click"] / row["pre_imp"] * 100))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
        "diff_cpm": lambda row: (
            cround((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
        "pct_diff_cpm": lambda row: (
            cround(
                ((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                / (row["pre_spend"] / row["pre_imp"] * 1000)
                * 100
            )
            if row["pre_imp"] > 0 and row["imp"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "diff_cpc": lambda row: (
            cround((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
            if row["pre_click"] > 0 and row["click"] > 0
            else None
        ),
        "pct_diff_cpc": lambda row: (
            cround(
                ((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                / (row["pre_spend"] / row["pre_click"])
                * 100
            )
            if row["pre_click"] > 0 and row["click"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "diff_cpa": lambda row: (
            cround((row["spend"] / row["plan"]) - (row["pre_spend"] / row["pre_plan"]))
            if row["pre_plan"] > 0 and row["plan"] > 0
            else None
        ),
        "pct_diff_cpa": lambda row: (
            cround(
                ((row["spend"] / row["plan"]) - (row["pre_spend"] / row["pre_plan"]))
                / (row["pre_spend"] / row["pre_plan"])
                * 100
            )
            if row["pre_plan"] > 0 and row["plan"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "diff_cps": lambda row: (
            cround((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
            if row["pre_contract"] > 0 and row["contract"] > 0
            else None
        ),
        "pct_diff_cps": lambda row: (
            cround(
                ((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                / (row["pre_spend"] / row["pre_contract"])
                * 100
            )
            if row["pre_contract"] > 0 and row["contract"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "diff_plan_cvr": lambda row: (
            cround((row["plan"] / row["info"] * 100) - (row["pre_plan"] / row["pre_info"] * 100))
            if row["info"] > 0 and row["pre_info"] > 0
            else None
        ),
        "diff_contract_cvr": lambda row: (
            cround((row["contract"] / row["plan"] * 100) - (row["pre_contract"] / row["pre_plan"] * 100))
            if row["plan"] > 0 and row["pre_plan"] > 0
            else None
        ),
        "diff_roas": lambda row: (
            cround(
                ((row["contract"] * d4_price[row["insurance"]] / row["spend"]) * 100)
                - ((row["pre_contract"] * d4_price[row["insurance"]] / row["pre_spend"]) * 100)
            )
            if row["pre_spend"] > 0 and row["spend"] > 0
            else None
        ),
    }


def get_d4_total_metric_formulas() -> dict:
    """D4 전체 성과 요약용 메트릭 반환"""
    return {
        "diff_imp": lambda row: round(row["imp"] - row["pre_imp"]),
        "pct_diff_imp": lambda row: (
            cround((Decimal(row["imp"]) - Decimal(row["pre_imp"])) / Decimal(row["pre_imp"]) * 100)
            if row["pre_imp"] != 0
            else None
        ),
        "diff_click": lambda row: round(row["click"] - row["pre_click"]),
        "pct_diff_click": lambda row: (
            cround((Decimal(row["click"]) - Decimal(row["pre_click"])) / Decimal(row["pre_click"]) * 100)
            if row["pre_click"] != 0
            else None
        ),
        "diff_spend": lambda row: round(row["spend"] - row["pre_spend"]),
        "pct_diff_spend": lambda row: (
            cround((Decimal(row["spend"]) - Decimal(row["pre_spend"])) / Decimal(row["pre_spend"]) * 100)
            if row["pre_spend"] != 0
            else None
        ),
        "diff_contract": lambda row: round(row["contract"] - row["pre_contract"]),
        "pct_diff_contract": lambda row: (
            cround((Decimal(row["contract"]) - Decimal(row["pre_contract"])) / Decimal(row["pre_contract"]) * 100)
            if row["pre_contract"] != 0
            else None
        ),
        "diff_revenue": lambda row: round(row["revenue"] - row["pre_revenue"]),
        "pct_diff_revenue": lambda row: (
            cround((Decimal(row["revenue"]) - Decimal(row["pre_revenue"])) / Decimal(row["pre_revenue"]) * 100)
            if row["pre_revenue"] != 0
            else None
        ),
        "cpm": lambda row: (
            cround((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
            if row["pre_imp"] > 0 and row["imp"] > 0
            else None
        ),
        "pct_cpm": lambda row: (
            cround(
                ((row["spend"] / row["imp"] * 1000) - (row["pre_spend"] / row["pre_imp"] * 1000))
                / (row["pre_spend"] / row["pre_imp"] * 1000)
                * 100
            )
            if row["pre_imp"] > 0 and row["imp"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "cpc": lambda row: (
            cround((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
            if row["pre_click"] > 0 and row["click"] > 0
            else None
        ),
        "pct_cpc": lambda row: (
            cround(
                ((row["spend"] / row["click"]) - (row["pre_spend"] / row["pre_click"]))
                / (row["pre_spend"] / row["pre_click"])
                * 100
            )
            if row["pre_click"] > 0 and row["click"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "cps": lambda row: (
            cround((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
            if row["pre_contract"] > 0 and row["contract"] > 0
            else None
        ),
        "pct_cps": lambda row: (
            cround(
                ((row["spend"] / row["contract"]) - (row["pre_spend"] / row["pre_contract"]))
                / (row["pre_spend"] / row["pre_contract"])
                * 100
            )
            if row["pre_contract"] > 0 and row["contract"] > 0 and row["pre_spend"] > 0
            else None
        ),
        "roas": lambda row: (
            cround(((row["revenue"] / row["spend"]) * 100) - ((row["pre_revenue"] / row["pre_spend"]) * 100))
            if row["pre_spend"] > 0 and row["spend"] > 0
            else None
        ),
    }


def get_d1_10_metric_formulas() -> dict:
    """D1_10 리포트용 메트릭 반환"""
    return {
        "diff_goal_rank": lambda row: round(row["goal_rank"] - row["pre_goal_rank"]),
        "diff_goal_bid": lambda row: round(row["goal_bid"] - row["pre_goal_bid"]),
    }


def get_d1_15_metric_formulas() -> dict:
    """D1_15 리포트용 메트릭 반환"""
    return {
        "diff_cur_rank": lambda row: round(row["cur_rank"] - row["pre_cur_rank"]),
        "diff_cur_bid": lambda row: round(row["cur_bid"] - row["pre_cur_bid"]),
    }
