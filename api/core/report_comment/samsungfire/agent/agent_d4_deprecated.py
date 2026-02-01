"""Depreacated (will be removed soon)"""

import concurrent.futures
import json
import os
import re
import time

import pandas as pd
from langchain.agents import AgentExecutor, create_react_agent
from langchain.chat_models import init_chat_model
from langchain.tools import Tool
from langchain_core.prompts import ChatPromptTemplate, PromptTemplate, SystemMessagePromptTemplate
from sqlalchemy import create_engine, text

from api.common.config.setting import get_common_key, get_db_samsungfire_key
from api.common.util.logger import log_core, setup_logger
from api.core.report_comment.samsungfire import config as C
from api.core.report_comment.samsungfire import util as metric_util

logger = setup_logger(__name__)


def get_engine():
    db = get_db_samsungfire_key()
    user = db["DB_USER"]
    password = db["DB_PASSWORD"]
    host = db["DB_HOST"]
    port = db["DB_PORT"]
    name = db["DB_NAME"]

    db_uri = f"postgresql://{user}:{password}@{host}:{port}/{name}"
    return create_engine(db_uri)


def get_sys_prompt(report_name, step):
    """각 tool 및 step에 해당하는 프롬프트 불러오기"""
    sys_prompt_path = os.path.join(C.Path.PROMPTS_PATH, f"{report_name}", f"{report_name}_{step}.txt")
    sys_prompt = open(sys_prompt_path, "r", encoding="utf-8").read()
    return sys_prompt


def sql_tool(report_option, agent_input):
    """SQL 쿼리 실행 및 결과 반환"""
    logger.info(f"\nExecuting sql_tool() ...\n")
    agent_input = eval(agent_input)
    engine = get_engine()

    sql_template = get_sys_prompt(report_option["report_name"], step="sql_tool")
    depth_to_index_cols = {
        "insurance": "insurance",
        "category": "insurance, category",
        "device": "insurance, category, device",
        "media": "insurance, category, device, media",
    }
    report_date_format = report_option["report_date"]["rd_date"][2:].replace("-", "")
    sql_tool_result = {}
    for depth in agent_input["depth"]:
        index_cols = depth_to_index_cols[depth]
        formatted_sql = sql_template.format(
            target=agent_input["target"],
            depth=index_cols,
            report_name=report_option["report_name"].lower(),
            report_date=report_date_format,
            depth_suffix=depth,
        )
        logger.info(f"\nsql_tool input query:\n{formatted_sql}")

        with engine.connect() as connection:
            result = connection.execute(text(formatted_sql))
            rows = result.fetchall()
            colnames = result.keys()
            depth_key = depth.split(", ")[-1]
            sql_tool_result[depth_key] = [dict(zip(colnames, row)) for row in rows]

    sql_tool_result = json.dumps(sql_tool_result, ensure_ascii=False)
    logger.info(f"\nsql_tool result:\n{str(sql_tool_result)}")
    return sql_tool_result


def fmt_val(value, key):
    if value is None or value == 0:
        return "-"
    if key in [
        "pct_imp",
        "pct_click",
        "pct_spend",
        "pct_info",
        "pct_plan",
        "pct_contract",
        "pct_revenue",
        "plan_cvr",
        "contract_cvr",
        "cpa",
        "ctr",
        "roas",
        "pct_cpa",
        "pct_cpc",
        "pct_cps",
        "pct_cpm",
    ]:
        formatted_value = f"{int(value) if value % 1 == 0 else value:.1f}".rstrip("0").rstrip(".")
        return f"+{formatted_value}" if value > 0 else formatted_value
    return f"+{value:,}" if value > 0 else f"{value:,}"


def fmt_money(value):
    if value is None or value == 0:
        return "-원"
    if value % 1 == 0:
        formatted = f"{int(value):,}"
    else:
        formatted = f"{value:,.1f}".rstrip("0").rstrip(".")
    return f"+{formatted}원" if value > 0 else f"{formatted}원"


def transform_context_tool(sql_tool_result):
    """SQL 결과를 문자열로 변환"""
    logger.info(f"\nExecuting transform_context_tool() ...\n")
    data = json.loads(sql_tool_result)

    if not data.get("insurance") or len(data["insurance"]) == 0:
        return "해당 보종 데이터가 존재하지 않습니다."

    def format_metrics(row):
        metrics = [
            ("ROAS", "roas", None, "%p"),
            ("체결", "contract", "pct_contract", "건"),
            ("매출", "revenue", "pct_revenue", "원"),
            ("설계", "plan", "pct_plan", "건"),
            ("CPS", "cps", "pct_cps", "원"),
            ("클릭", "click", "pct_click", "건"),
            ("광고비", "spend", "pct_spend", "원"),
            ("CPA", "cpa", "pct_cpa", "원"),
            ("노출", "imp", "pct_imp", "건"),
            ("체결율", "contract_cvr", None, "%p"),
            ("CPC", "cpc", "pct_cpc", "원"),
            ("CTR", "ctr", None, "%p"),
            ("정보입력", "info", "pct_info", "건"),
            ("설계율", "plan_cvr", None, "%p"),
        ]

        metric_sorted = []
        for label, key, pct_key, unit in metrics:
            value = row.get(key)
            pct = row.get(pct_key)

            if key in ["contract", "revenue", "roas"] and (value is None or value == 0):
                metric_sorted.append((0, f"{label} 변화없음"))
                continue
            if value in [None, 0]:
                continue
            pct_abs = abs(pct) if pct not in [None, 0] else -1

            if value in [None, 0]:
                pct_abs = -1
            if unit == "원":
                val_str = fmt_money(value)
            elif unit in ["건", "%p"]:
                val_str = f"{fmt_val(value, key)}{unit}"
            pct_str = f"({fmt_val(pct, pct_key)}%)" if pct_key else ""

            metric_sorted.append((pct_abs, f"{label} {val_str}{pct_str}"))
        metric_sorted.sort(reverse=True)
        return ", ".join([metric for _, metric in metric_sorted])

    def analyze_hierarchy_structure():
        """
        드릴다운 계층 구조를 분석하여 중복 레벨 감지

        반환 구조:
        - type: "category_only" | "category_media" | "category_device_media"
        - main: 카테고리 데이터
        - devices: 디바이스 데이터 리스트 (category_device_media만)
        - medias: 매체 데이터 리스트 (category_media, category_device_media)
        """
        categories = data.get("category", [])
        devices = data.get("device", [])
        medias = data.get("media", [])

        # 성능 최적화: 카테고리별 데이터를 미리 그룹화
        devices_by_category = {}
        medias_by_category_device = {}

        for device in devices:
            cat = device["category"]
            devices_by_category.setdefault(cat, []).append(device)

        for media in medias:
            key = (media["category"], media["device"])
            medias_by_category_device.setdefault(key, []).append(media)

        hierarchy = {}

        for cat in categories:
            cat_name = cat["category"]
            cat_devices = devices_by_category.get(cat_name, [])
            num_devices = len(cat_devices)

            if num_devices == 0:
                # 디바이스 데이터 없음 (이론상 발생하지 않아야 함)
                continue

            elif num_devices == 1:
                # 디바이스 1개: 매체 개수에 따라 분기
                device = cat_devices[0]
                device_name = device["device"]
                cat_medias = medias_by_category_device.get((cat_name, device_name), [])

                if len(cat_medias) == 1:
                    # 디바이스 1개 + 매체 1개 → 카테고리만 표시
                    hierarchy[cat_name] = {
                        "type": "category_only",
                        "main": cat,
                    }
                else:
                    # 디바이스 1개 + 매체 여러 개 → 카테고리 + 매체
                    hierarchy[cat_name] = {
                        "type": "category_media",
                        "main": cat,
                        "medias": cat_medias,
                    }
            else:
                # 디바이스 여러 개 → 전체 계층 표시
                hierarchy[cat_name] = {
                    "type": "category_device_media",
                    "main": cat,
                    "devices": cat_devices,
                    "medias_by_device": medias_by_category_device,
                }

        return hierarchy

    # 계층 구조 분석
    hierarchy = analyze_hierarchy_structure()

    output = "[전체 성과 변화]\n"
    output += format_metrics(data["insurance"][0]) + "\n"

    # 각 카테고리별 리포트 생성
    for cat_name, cat_info in hierarchy.items():
        hierarchy_type = cat_info["type"]

        # 카테고리 레벨 출력
        output += f"\n[{cat_name}]\n"
        output += f"{cat_name}: " + format_metrics(cat_info["main"]) + "\n"

        if hierarchy_type == "category_only":
            # 단일 경로 (디바이스 1개 + 매체 1개): 하위 레벨 완전 생략
            # 모든 레벨이 동일한 데이터이므로 중복 방지
            pass

        elif hierarchy_type == "category_media":
            # 디바이스 1개 + 매체 여러 개: 디바이스 레벨 생략, 매체만 표시
            for media in cat_info["medias"]:
                output += f"ㄴ {cat_name} {media['media']}: " + format_metrics(media) + "\n"

        else:  # category_device_media
            # 디바이스 여러 개: 전체 계층 표시
            medias_by_device = cat_info["medias_by_device"]

            for device in cat_info["devices"]:
                device_name = device["device"]
                device_label = f"{cat_name} {device_name}"

                # 디바이스 레벨 출력
                output += f"ㄴ {device_label}: " + format_metrics(device) + "\n"

                # 해당 디바이스의 매체 데이터 조회
                device_medias = medias_by_device.get((cat_name, device_name), [])

                # 매체가 여러 개일 때만 매체 레벨 출력 (1개면 디바이스와 동일하므로 생략)
                if len(device_medias) > 1:
                    for media in device_medias:
                        media_label = f"{device_label} {media['media']}"
                        output += f"  ㄴ {media_label}: " + format_metrics(media) + "\n"

    transform_context_tool_result = output
    logger.info(f"\ntransform_context_tool_result:\n{str(transform_context_tool_result)}")
    return transform_context_tool_result


def generate_comment_tool(report_option, transform_context_tool_result):
    """성과 데이터 분석 코멘트 생성"""
    logger.info(f"\nExecuting generate_comment_tool() ...\n")
    sys_prompt = get_sys_prompt(report_option["report_name"], step="generate_comment_tool")
    Util = C.Util()
    prev_day_prefix = Util.get_prev_day_prefix(
        report_date=report_option["report_date"], report_name=report_option["report_name"]
    )
    sys_prompt_obj = PromptTemplate(template=sys_prompt, input_variables=["prev_day_prefix"])
    prompt_obj = ChatPromptTemplate.from_messages(
        [
            SystemMessagePromptTemplate(prompt=sys_prompt_obj),
            ("human", "{input}"),
        ]
    )

    formatted_transform_context_tool_result = f"\nInput:\n {str(transform_context_tool_result)} \n\nOutput:\n"

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    generate_comment_tool_llm = init_chat_model("openai:gpt-4.1", api_key=openai_api_key, timeout=300)
    response = generate_comment_tool_llm.invoke(
        prompt_obj.format_messages(input=formatted_transform_context_tool_result, prev_day_prefix=prev_day_prefix)
    )
    generate_comment_tool_result = response.content
    logger.info(f"\ngenerate_comment_tool result:\n{generate_comment_tool_result}\n")
    return generate_comment_tool_result


def generate_total_comment_tool(report_option):
    """전체 성과 요약 코멘트 생성"""
    logger.info(f"\nExecuting generate_total_comment_tool() ...\n")
    engine = get_engine()
    sql_template = get_sys_prompt(report_option["report_name"], step="generate_total_comment_tool")
    Util = C.Util()
    prev_day_prefix = Util.get_prev_day_prefix(
        report_date=report_option["report_date"], report_name=report_option["report_name"]
    )
    report_date_format = report_option["report_date"]["rd_date"][2:].replace("-", "")
    formatted_sql = sql_template.format(
        report_name=report_option["report_name"].lower(), report_date=report_date_format
    )

    # 보종 단위 성과 피벗 테이블 가져오기
    with engine.connect() as connection:
        result = connection.execute(text(formatted_sql))
    df = pd.DataFrame(result.fetchall(), columns=result.keys())

    if df.empty:
        logger.warning("SQL result contains no data for generate_total_comment_tool")
        return f"전체 성과 데이터가 존재하지 않습니다."

    # 보종 단위 성과 피벗 테이블로부터 전체 성과 계산(매출, 퍼센트 지표를 전체 성과 단위에 맞게 계산)
    pre_total = df.drop(columns=["ins_pct_contract", "ins_pct_cps"])
    insurance_to_price = C.Col.D4_PRICE
    pre_total["pre_revenue"] = df.apply(
        lambda row: round(row["pre_contract"] * insurance_to_price.get(row["insurance"], 0)), axis=1
    )
    pre_total["revenue"] = df.apply(
        lambda row: round(row["contract"] * insurance_to_price.get(row["insurance"], 0)), axis=1
    )

    num_cols = pre_total.select_dtypes(include=["number"]).columns
    total = pd.DataFrame(pre_total[num_cols].sum()).transpose()
    metric_formula = metric_util.get_d4_total_metric_formulas()
    for metric, formula in metric_formula.items():
        total[metric] = total.apply(formula, axis=1)

    pre_total_pf_result = f"""{prev_day_prefix} 比 광고비 {fmt_money(total['diff_spend'].iloc[0])}({fmt_val(total['pct_diff_spend'].iloc[0], 'pct_spend')}%),
    노출 {fmt_val(round(total['diff_imp'].iloc[0]), 'imp')}건({fmt_val(total['pct_diff_imp'].iloc[0], 'pct_imp')}%),
    체결 {fmt_val(round(total['diff_contract'].iloc[0]), 'contract')}건({fmt_val(total['pct_diff_contract'].iloc[0], 'pct_contract')}%),
    매출 {fmt_money(total['diff_revenue'].iloc[0])}({fmt_val(total['pct_diff_revenue'].iloc[0], 'pct_revenue')}%),
    ROAS {fmt_val(total['roas'].iloc[0], 'roas')}%p,
    CPC {fmt_money(total['cpc'].iloc[0])}({fmt_val(total['pct_cpc'].iloc[0], 'pct_cpc')}%),
    CPM {fmt_money(total['cpm'].iloc[0])}({fmt_val(total['pct_cpm'].iloc[0], 'pct_cpm')}%)\n\n
    """

    # 보종별 상승/감소 Top K 계산
    total_pf_result = refine_currency_tool(pre_total_pf_result.strip().replace("\n", "").replace("  ", " "))

    top_k_contract = df.nlargest(5, "ins_pct_contract")[["insurance", "ins_pct_contract"]]
    top_k_cps_inc = df.nlargest(5, "ins_pct_cps")[["insurance", "ins_pct_cps"]]
    top_k_cps_dec = df.nsmallest(5, "ins_pct_cps")[["insurance", "ins_pct_cps"]]

    top_k_result = ""

    top_k_result += f"*{prev_day_prefix} 대비 체결 상승 TOP 보종*\n"
    for _, row in top_k_contract.iterrows():
        insurance = row["insurance"]
        pct_contract = row["ins_pct_contract"]
        top_k_result += f"    • {insurance} {fmt_val(pct_contract, 'pct_contract')}%\n"

    top_k_result += f"\n*{prev_day_prefix} 대비 CPS 상승 TOP 보종*\n"
    for _, row in top_k_cps_inc.iterrows():
        insurance = row["insurance"]
        pct_cps = row["ins_pct_cps"]
        top_k_result += f"    • {insurance} {fmt_val(pct_cps, 'pct_cps')}%\n"

    top_k_result += f"\n*{prev_day_prefix} 대비 CPS 감소 TOP 보종*\n"
    for _, row in top_k_cps_dec.iterrows():
        insurance = row["insurance"]
        pct_cps = row["ins_pct_cps"]
        top_k_result += f"    • {insurance} {fmt_val(pct_cps, 'pct_cps')}%\n"
    top_k_result = top_k_result.replace("-%", "0%")

    generate_total_comment_tool_result = f"*[전체 성과 요약]*\n{total_pf_result}\n\n\n{top_k_result}"
    logger.info(f"\ngenerate_total_comment_tool_result: {generate_total_comment_tool_result}\n")
    return generate_total_comment_tool_result


def review_comment_tool(report_option, generate_comment_tool_result):
    """분석 결과 오류 점검"""
    logger.info(f"\nExecuting review_comment_tool() ...\n")
    sys_prompt = get_sys_prompt(report_option["report_name"], step="review_comment_tool")
    Util = C.Util()
    prev_day_prefix = Util.get_prev_day_prefix(
        report_date=report_option["report_date"], report_name=report_option["report_name"]
    )
    sys_prompt_obj = PromptTemplate(template=sys_prompt, input_variables=["prev_day_prefix"])

    prompt_obj = ChatPromptTemplate.from_messages(
        [
            SystemMessagePromptTemplate(prompt=sys_prompt_obj),
            ("human", "{input}"),
        ]
    )

    formatted_generate_comment_tool = f"\nInput:\n {str(generate_comment_tool_result)} \n\nOutput:\n"

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    review_comment_tool_llm = init_chat_model("openai:gpt-4.1", api_key=openai_api_key, timeout=300)
    response = review_comment_tool_llm.invoke(
        prompt_obj.format_messages(input=formatted_generate_comment_tool, prev_day_prefix=prev_day_prefix)
    )
    review_comment_tool_result = response.content
    logger.info(f"\nreview_comment_tool result:\n{review_comment_tool_result}\n")
    return review_comment_tool_result


def refine_currency_tool(review_comment_tool_result):
    """금액 데이터 표기 변환"""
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


@log_core("report_comment")
def report_agent(agent_input, report_option):
    """병렬 처리 프로세스에서 개별 입력 처리"""
    sql_tool_result = sql_tool(
        report_option=report_option, agent_input=str({"target": agent_input["target"], "depth": agent_input["depth"]})
    )
    transform_context_tool_result = str(
        {"AD_PERFORMANCE_DATA": transform_context_tool(sql_tool_result=sql_tool_result)}
    )

    generate_comment_tool_obj = Tool.from_function(
        func=lambda x: generate_comment_tool(report_option=report_option, transform_context_tool_result=x),
        name="generate_comment_tool",
        description="Analyze provided AD_PERFORMANCE_DATA and generate report comment using LLM",
    )

    review_comment_tool_obj = Tool.from_function(
        func=lambda x: review_comment_tool(report_option=report_option, generate_comment_tool_result=x),
        name="review_comment_tool",
        description="Review the final report comment using LLM",
    )

    tools = [generate_comment_tool_obj, review_comment_tool_obj]
    react_sys_prompt = get_sys_prompt(report_option["report_name"], step="execute_agent")
    react_prompt_obj = ChatPromptTemplate.from_messages(
        [
            ("system", react_sys_prompt),
            ("user", "{input}"),
            ("ai", "{agent_scratchpad}"),
        ]
    )

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    execute_agent_llm = init_chat_model("openai:gpt-4.1", api_key=openai_api_key, timeout=300)
    report_agent_obj = create_react_agent(llm=execute_agent_llm, tools=tools, prompt=react_prompt_obj)
    agent_executor = AgentExecutor(agent=report_agent_obj, tools=tools, handle_parsing_errors=True)

    response = agent_executor.invoke(
        {"input": transform_context_tool_result, "report_option": report_option, "agent_scratchpad": []}
    )
    refined_response = refine_currency_tool(response["output"])

    return agent_input["target"], refined_response


@log_core("report_comment")
def execute_report_agent(agent_inputs, report_option):
    """에이전트 실행 및 입력 병렬 처리"""
    logger.info(f"\nExecuting report_agent ...\n")
    start_time = time.time()

    # 단가 기준월 정보 가져오기
    d4_price_period = report_option.get("d4_price_period", "알 수 없음")
    logger.info(f"\n보종 단가 정보: {len(C.Col.D4_PRICE)}개 보종 (기준월: {d4_price_period})")
    logger.info(f"D4_PRICE 데이터: {dict(sorted(C.Col.D4_PRICE.items()))}\n")

    generate_total_comment_tool_result = generate_total_comment_tool(report_option)

    report_agent_result = {}
    with concurrent.futures.ThreadPoolExecutor() as agent_executor:
        futures = {}
        for index, agent_input in enumerate(agent_inputs):
            future = agent_executor.submit(report_agent, agent_input, report_option)
            futures[future] = index

        ordered_futures = [None] * len(agent_inputs)
        for future in concurrent.futures.as_completed(futures.keys()):
            index = futures[future]
            target, result = future.result()
            ordered_futures[index] = (target, result.replace("\n\n", "\n"))

        for target, result in ordered_futures:
            report_agent_result[target] = result

    formatted_report_agent_result = ""
    formatted_report_agent_result += f"{generate_total_comment_tool_result}\n\n\n"
    for target, report in report_agent_result.items():
        formatted_report_agent_result += f"*[{target}]*\n\n{report}\n\n\n"

    end_time = time.time()
    duration = end_time - start_time
    minutes, seconds = divmod(duration, 60)
    logger.info(f"\nExecution time: {int(minutes)}m {seconds:.2f}s")
    return formatted_report_agent_result
