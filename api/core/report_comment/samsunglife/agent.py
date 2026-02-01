import datetime
import json
import re

import pandas as pd
from sqlalchemy import text

from api.common.util.logger import log_core, setup_logger
from api.core.report_comment.samsunglife import config as C

logger = setup_logger(__name__)


def sql_tool(report_option):
    """SQL 쿼리 실행 및 결과 반환"""
    logger.info(f"\nExecuting sql_tool() ...\n")
    engine = C.Util.get_engine()

    sql_template = C.Util.get_sys_prompt(step="sql_tool")
    report_types = ["sa", "bs", "da", "da_acc", "da_ad", "jh"]
    sql_cols = [
        (", ").join(i)
        for i in [
            C.Col.SQL_COL_SA,
            C.Col.SQL_COL_BS,
            C.Col.SQL_COL_DA,
            C.Col.SQL_COL_DA_ACC,
            C.Col.SQL_COL_DA_AD,
            C.Col.SQL_COL_JH,
        ]
    ]
    date_format = report_option["report_date"]["rd_date"][2:].replace("-", "")
    sql_tool_result = {}
    for report_type, sql_col in zip(report_types, sql_cols):
        formatted_sql = sql_template.format(
            columns=sql_col,
            report_type=report_type,
            report_date=date_format,
        )
        logger.info(f"\nsql_tool input query:\n{formatted_sql}")

        with engine.connect() as connection:
            result = connection.execute(text(formatted_sql))
            rows = result.fetchall()
            colnames = result.keys()
            sql_tool_result[report_type] = [dict(zip(colnames, row)) for row in rows]

    sql_tool_result = json.dumps(sql_tool_result, ensure_ascii=False)
    logger.info(f"\nsql_tool result:\n{str(sql_tool_result)}")

    return sql_tool_result


def fmt_val(value, key):
    """증감 수치 데이터 표기 변환(예: 144.20 → +144.2)"""
    if value == 0:
        return "±0"
    if value is None or str(value).lower() == "nan":
        return "-"
    if key in [
        "pct_diff_click",
        "pct_diff_spend",
        "pct_diff_contract_complete",
        "pct_diff_cpa",
        "diff_contract_cvr",
        "diff_ctr",
    ]:
        formatted_value = f"{int(value) if value % 1 == 0 else value:.1f}".rstrip("0").rstrip(".")
        return f"+{formatted_value}" if value > 0 else formatted_value

    r_value = int(value) if value % 1 == 0 else value
    return f"+{r_value:,}" if value > 0 else f"{r_value:,}"


def fmt_currency(value):
    """증감 금액 데이터 표기 변환(예: 231100.0 → 231,100.0)"""
    if value is None or value == 0 or str(value).lower() == "nan":
        return "-"
    if value % 1 == 0:
        formatted = f"{int(value):,}"
    else:
        formatted = f"{value:,.1f}".rstrip("0").rstrip(".")
    return f"+{formatted}" if value > 0 else f"{formatted}"


def refine_currency(review_comment_tool_result):
    """금액 데이터 표기 변환(예: 231,100.0원 → 23만원)"""
    logger.info(f"\nExecuting refine_currency_tool() ...\n")
    pattern = re.compile(r"([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?)(원)")

    def convert(match):
        raw_str = match.group(1)
        raw_number = raw_str.replace(",", "")
        num = float(raw_number)
        abs_num = abs(num)
        sign = "-" if raw_str.startswith("-") else "+" if raw_str.startswith("+") else ""

        if abs_num < 1_000:
            return f"{sign}{int(abs_num)}원"
        elif abs_num < 10_000:
            converted = round(abs_num / 1_000, 1)
            converted_str = f"{int(converted)}" if converted.is_integer() else f"{converted}"
            return f"{sign}{converted_str}천원"
        else:
            converted = round(abs_num / 10_000, 1)
            converted_str = f"{int(converted)}" if converted.is_integer() else f"{converted}"
            return f"{sign}{converted_str}만원"

    refine_currency_tool_result = pattern.sub(convert, review_comment_tool_result)
    logger.info(f"\nrefine_currency_tool result:\n{refine_currency_tool_result}\n")
    return refine_currency_tool_result


def report_comment_tool(sql_tool_result, report_option):
    """SQL 결과를 1차 코멘트로 변환"""
    logger.info(f"\nExecuting report_comment_tool() ...\n")
    data = json.loads(sql_tool_result)
    prev_day_prefix = C.Util.get_prev_day_prefix(report_option["report_date"]["rd_date"])
    cur_day_prefix = C.Util.get_cur_day_prefix(report_option["report_date"]["rd_date"])

    SA = pd.DataFrame(data["sa"]).sort_values("int_contract_complete", ascending=False).reset_index(drop=True)
    sa_contract_sum = int(SA["int_contract_complete"].sum())
    sa_spend_sum = SA["spend"].sum().round(1)
    if sa_contract_sum == 0:
        sa_comment = f"*SA:* {cur_day_prefix} 내부 실적 기준 청약 미발생, 광고비 {sa_spend_sum:,.1f}원 소진"
    else:
        sa_comment = f"*SA:* {cur_day_prefix} 내부 실적 기준 청약 총 {sa_contract_sum}건 기록\n"

        for _, i in SA.iterrows():
            if i["int_contract_complete"] != 0:
                ins = f"[{i['ins_detail']}] 청약 {int(i['int_contract_complete'])}건 발생"
                if i["cpa"] != 0:
                    ins += f", 청약단가 {i['cpa']:,.1f}원 기록 "
            else:
                ins = f"[{i['ins_detail']}] 청약 미발생으로 소재 노출 비중 및 입찰 순위 재점검 필요, 광고비 {i['spend']:,.1f}원 소진 "

            diff_click = fmt_val(i["diff_click"], "diff_click")
            pct_diff_click = fmt_val(i["pct_diff_click"], "pct_diff_click")
            diff_ctr = fmt_val(i["diff_ctr"], "diff_ctr")
            diff_spend = fmt_currency(i["diff_spend"])
            pct_diff_spend = fmt_val(i["pct_diff_spend"], "pct_diff_spend")
            diff_contract_cvr = fmt_val(i["diff_contract_cvr"], "diff_contract_cvr")
            diff_contract_complete = fmt_val(i["diff_contract_complete"], "diff_contract_complete")
            pct_diff_contract_complete = fmt_val(i["pct_diff_contract_complete"], "pct_diff_contract_complete")
            diff_cpa = fmt_currency(i["diff_cpa"])
            pct_diff_cpa = fmt_val(i["pct_diff_cpa"], "pct_diff_cpa")

            valid_metrics = []
            if diff_click != "-" and pct_diff_click != "-":
                if diff_click != "±0":
                    valid_metrics.append(f"클릭 {diff_click}건({pct_diff_click}%)")
                else:
                    valid_metrics.append(f"클릭 ±0건")

            if diff_ctr != "-":
                valid_metrics.append(f"CTR {diff_ctr}%")

            if diff_spend != "-" and pct_diff_spend != "-":
                if diff_spend != "±0":
                    valid_metrics.append(f"광고비 {diff_spend}원({pct_diff_spend}%)")
                else:
                    valid_metrics.append(f"광고비 ±0원")

            if diff_contract_cvr != "-":
                valid_metrics.append(f"청약률 {diff_contract_cvr}%p")

            if diff_contract_complete != "-" and pct_diff_contract_complete != "-":
                if diff_contract_complete != "±0":
                    if pct_diff_contract_complete[0] == "+" and float(pct_diff_contract_complete[1:]) > 50.0:
                        valid_metrics.append(f"*청약 {diff_contract_complete}건({pct_diff_contract_complete}%)*")
                    else:
                        valid_metrics.append(f"청약 {diff_contract_complete}건({pct_diff_contract_complete}%)")
                else:
                    valid_metrics.append(f"청약 ±0건")

            if diff_cpa != "-" and pct_diff_cpa != "-":
                if diff_cpa != "±0":
                    if pct_diff_cpa[0] == "+" and float(pct_diff_cpa[1:]) >= 100.0:
                        valid_metrics.append(f"*청약단가 {diff_cpa}원({pct_diff_cpa}%)*")
                    else:
                        valid_metrics.append(f"청약단가 {diff_cpa}원({pct_diff_cpa}%)")
                else:
                    valid_metrics.append(f"청약단가 ±0원")

            if len(valid_metrics) > 0:
                ins += f"→ {prev_day_prefix} 대비 "
                ins += ", ".join(valid_metrics) + "\n"
            else:
                ins += "\n"
            sa_comment += ins
        sa_comment = refine_currency(sa_comment)
    logger.info(f"\nSA comment:\n{sa_comment}\n")
    logger.info(f"\nSA comment:\n{sa_comment}\n")

    BS = pd.DataFrame(data["bs"]).sort_values("diff_contract_complete", ascending=False).reset_index(drop=True)
    bs_contract_sum = int(BS["int_contract_complete"].sum())
    if bs_contract_sum == 0:
        bs_comment = f"*BS:* {cur_day_prefix} 내부 실적 기준 청약 미발생"
    else:
        bs_comment = f"*BS:* {cur_day_prefix} 내부 실적 기준 청약 총 {bs_contract_sum}건 기록\n"
        for _, i in BS.iterrows():

            diff_contract_complete = fmt_val(i["diff_contract_complete"], "diff_contract_complete")
            pct_diff_contract_complete = fmt_val(i["pct_diff_contract_complete"], "pct_diff_contract_complete")
            diff_ctr = fmt_val(i["diff_ctr"], "diff_ctr")
            spend = i["spend"]
            int_contract_complete = int(i["int_contract_complete"])

            if spend == 0 and int_contract_complete == 0:
                continue
            ins = f"{i['media']} {i['ins_detail']}"

            valid_metrics = []
            if diff_contract_complete != "-" and pct_diff_contract_complete != "-":
                if diff_contract_complete != "±0":
                    valid_metrics.append(f"청약 완료 {diff_contract_complete}건({pct_diff_contract_complete}%)")
                else:
                    valid_metrics.append(f"청약 완료 ±0건")

            if diff_ctr != "-":
                valid_metrics.append(f"CTR {diff_ctr}%")

            conversion = ""
            if spend == 0 and int_contract_complete != 0:
                conversion += f", 교차 전환 {int_contract_complete}건 발생"

            if len(valid_metrics) == 0 and conversion == "":
                continue

            if len(valid_metrics) > 0:
                ins += f", {prev_day_prefix} 대비 "
                ins += ", ".join(valid_metrics)

            if conversion != "":
                ins += conversion

            bs_comment += ins + "\n"

    logger.info(f"\nBS comment:\n{bs_comment}\n")
    logger.info(f"\nBS comment:\n{bs_comment}\n")

    DA = pd.DataFrame(data["da"]).sort_values("diff_contract_complete", ascending=False).reset_index(drop=True)
    DA_acc = pd.DataFrame(data["da_acc"])

    for metric, formula in C.Metric.FORMULA_DA.items():
        DA[metric] = DA.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)
        DA_acc[metric] = DA_acc.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)

    da_contract_sum = int(DA["int_contract_complete"].sum())
    da_cpa_mean = DA["cpa"].mean()

    stat_cols = [
        "int_contract_complete",
        "pre_int_contract_complete",
        "click",
        "pre_click",
        "imp",
        "pre_imp",
        "spend",
        "pre_spend",
    ]
    da_by_media = DA.groupby("media")[stat_cols].sum().reset_index()
    da_acc_by_media = DA_acc.groupby("media")[["click", "spend", "int_contract_complete"]].sum().reset_index()

    for metric, formula in C.Metric.FORMULA_DA.items():
        da_by_media[metric] = da_by_media.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)
        da_acc_by_media[metric] = da_acc_by_media.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)

    if da_contract_sum == 0:
        da_comment = f"*DA:* {cur_day_prefix} 내부 실적 기준 청약 미발생"
    else:
        da_comment = (
            f"*DA:* {cur_day_prefix} 내부 실적 기준 청약 총 {da_contract_sum}건 / 청약 단가 {da_cpa_mean:,.1f}원\n"
        )

        cpa_sorted = da_by_media.nlargest(3, "cpa")["media"].tolist()
        cpa_values = cpa_sorted + ["-"] * (3 - len(cpa_sorted))
        cpa_top1, cpa_top2, cpa_top3 = cpa_values
        da_comment += f"\n{cur_day_prefix} 기준 {cpa_top1} > {cpa_top2} > {cpa_top3} 순으로 청약단가 우수\n"
        cvr_values = da_by_media.nlargest(3, "cvr")["media"].tolist()
        cvr_values = cvr_values + ["-"] * (3 - len(cvr_values))
        cvr_top1, cvr_top2, cvr_top3 = cvr_values
        da_comment += f"{cur_day_prefix} 기준 {cvr_top1} > {cvr_top2} > {cvr_top3} 순으로 청약률 우수\n"

        cpa_acc_sorted = da_acc_by_media.nlargest(3, "cpa")["media"].tolist()
        cpa_acc_values = cpa_acc_sorted + ["-"] * (3 - len(cpa_acc_sorted))
        cpa_acc_top1, cpa_acc_top2, cpa_acc_top3 = cpa_acc_values
        da_comment += f"누적 기준 {cpa_acc_top1} > {cpa_acc_top2} > {cpa_acc_top3} 순으로 청약단가 우수\n"
        cvr_acc_sorted = da_acc_by_media.nlargest(3, "cvr")["media"].tolist()
        cvr_acc_values = cvr_acc_sorted + ["-"] * (3 - len(cvr_acc_sorted))
        cvr_acc_top1, cvr_acc_top2, cvr_acc_top3 = cvr_acc_values
        da_comment += f"누적 기준 {cvr_acc_top1} > {cvr_acc_top2} > {cvr_acc_top3} 순으로 청약률 우수\n"

        da_comment += "\n"
        for _, i in da_by_media.iterrows():
            int_contract_complete = int(i["int_contract_complete"])
            diff_contract_cvr = fmt_val(i["diff_contract_cvr"], "diff_contract_cvr")
            pct_diff_cpa = fmt_val(i["pct_diff_cpa"], "pct_diff_cpa")

            if int_contract_complete == 0:
                da_comment += f"{i['media']} : {cur_day_prefix} 청약 미발생\n"
            else:
                cpa = fmt_currency(i["cpa"])

                valid_metrics = []

                if diff_contract_cvr != "-" and diff_contract_cvr != "±0":
                    valid_metrics.append(f"CVR {diff_contract_cvr}%p")
                elif diff_contract_cvr == "±0":
                    valid_metrics.append(f"CVR 동수준")

                if pct_diff_cpa != "-" and pct_diff_cpa != "±0":
                    valid_metrics.append(f"CPA {pct_diff_cpa}%")
                elif pct_diff_cpa == "±0":
                    valid_metrics.append(f"CPA 동수준")

                metrics_text = ", ".join(valid_metrics) if valid_metrics else ""

                if metrics_text:
                    da_comment += f"{i['media']} : {cur_day_prefix} 청약 총 {int_contract_complete}건, 청약단가 약 {cpa}원 기록, {cur_day_prefix} 대비 {metrics_text}\n"
                else:
                    da_comment += (
                        f"{i['media']} : {cur_day_prefix} 청약 총 {int_contract_complete}건, 청약단가 약 {cpa}원 기록\n"
                    )

        da_comment += "\n"
        for _, i in DA.iterrows():

            diff_contract_complete = fmt_val(i["diff_contract_complete"], "diff_contract_complete")
            cpa = fmt_currency(i["cpa"])
            pct_diff_cpa = fmt_val(i["pct_diff_cpa"], "pct_diff_cpa")
            diff_ctr = fmt_val(i["diff_ctr"], "diff_ctr")
            diff_contract_cvr = fmt_val(i["diff_contract_cvr"], "diff_contract_cvr")
            spend = i["spend"]
            int_contract_complete = int(i["int_contract_complete"])

            if spend == 0 and int_contract_complete == 0:
                continue
            ins = f"{i['media']} {i['ins_detail']}"

            valid_metrics = []
            if diff_contract_complete != "-":
                if diff_contract_complete != "±0":
                    tmp = f"청약 완료 {diff_contract_complete}건"
                    if cpa != "-" and cpa != "±0":
                        tmp += f" / 청약단가 {cpa}원"
                    valid_metrics.append(tmp)
                else:
                    valid_metrics.append(f"청약 완료 동수준")

            if diff_ctr != "-" and diff_ctr != "±0":
                valid_metrics.append(f"CTR {diff_ctr}%")
            elif diff_ctr == "±0":
                valid_metrics.append(f"CTR 동수준")

            if diff_contract_cvr != "-" and diff_contract_cvr != "±0":
                valid_metrics.append(f"CVR {diff_contract_cvr}%p")
            elif diff_contract_cvr == "±0":
                valid_metrics.append(f"CVR 동수준")

            if pct_diff_cpa != "-" and pct_diff_cpa != "±0":
                valid_metrics.append(f"CPA {pct_diff_cpa}%")
            elif pct_diff_cpa == "±0":
                valid_metrics.append(f"CPA 동수준")

            if len(valid_metrics) == 0:
                continue

            if len(valid_metrics) > 0:
                ins += f", {prev_day_prefix} 대비 "
                ins += ", ".join(valid_metrics)

            da_comment += ins + "\n"
    da_comment = refine_currency(da_comment)
    logger.info(f"\nDA comment:\n{da_comment}\n")

    DA_AD = pd.DataFrame(data["da_ad"]).sort_values("int_contract_complete", ascending=False).reset_index(drop=True)

    # 날짜 포맷팅 로직 수정
    date_obj = datetime.datetime.strptime(report_option["report_date"]["rd_date"], "%Y-%m-%d")
    weekday = date_obj.weekday()

    if weekday == 0:  # 월요일인 경우
        cur_start, cur_end, _, _ = C.Util.get_default_dates(report_option["report_date"]["rd_date"])
        start = f"{cur_start.month}/{cur_start.day}"
        end = f"{cur_end.month}/{cur_end.day}"
        formatted_date = f"{start}~{end}"
    else:
        prev_day = date_obj - datetime.timedelta(days=1)
        formatted_date = f"{prev_day.month}/{prev_day.day}"

    da_ad_comment = f"*{formatted_date}일 DA 파트 내 청약 발생 광고 소재\n"

    ins = []
    for _, i in DA_AD.iterrows():
        if i["int_contract_complete"] != 0:
            ins.append(f"({i['ins_detail']}) {i['ad_usp']}, 청약 {int(i['int_contract_complete'])}건")

    da_ad_comment += "\n".join(ins) + "\n"
    logger.info(f"\nDA_AD comment:\n{da_ad_comment}\n")

    JH = pd.DataFrame(data["jh"]).sort_values("int_contract_complete", ascending=False).reset_index(drop=True)
    jh_contract_sum = int(JH["int_contract_complete"].sum())
    if jh_contract_sum == 0:
        jh_comment = f"*JH:* {cur_day_prefix} 내부 실적 기준 청약 미발생"
    else:
        jh_comment = f"*JH:* {cur_day_prefix} 내부 실적 기준 청약 총 {jh_contract_sum}건 기록\n"
        for _, i in JH.iterrows():
            if i["int_contract_complete"] != 0:
                ins = f"{i['ins_type']} {int(i['int_contract_complete'])}건, "
                jh_comment += ins
        jh_comment = jh_comment.rstrip(", ")
    logger.info(f"\nJH comment:\n{jh_comment}\n")
    logger.info(f"\nJH comment:\n{jh_comment}\n")
    merged_comment = (
        "\n" + sa_comment + "\n\n" + bs_comment + "\n\n" + da_comment + "\n\n" + da_ad_comment + "\n\n" + jh_comment
    )
    logger.info(f"\nmerged comment:\n{merged_comment}\n")
    logger.info(f"\nmerged comment:\n{merged_comment}\n")

    return merged_comment


@log_core("report_comment")
def report_agent(report_option):
    """report_comment_tool 실행"""
    try:
        sql_tool_result = sql_tool(report_option)
        report_comment_tool_result = report_comment_tool(sql_tool_result, report_option)
        logger.info(f"\nreport_comment_tool_result:\n{report_comment_tool_result}\n")
        logger.info(f"\nreport_comment_tool_result:\n{report_comment_tool_result}\n")
        return report_comment_tool_result
    except Exception as e:
        logger.error(f"Error occurred in samsunglife report_agent: {e}")
        logger.error(f"Error occurred in samsunglife report_agent: {e}")
        return None
