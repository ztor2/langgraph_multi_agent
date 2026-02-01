import concurrent.futures
import os
import time

import openai
from fastapi import HTTPException
from langchain.chat_models import init_chat_model
from langchain_community.agent_toolkits import create_sql_agent
from langchain_community.utilities import SQLDatabase
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder, PromptTemplate, SystemMessagePromptTemplate
from sqlalchemy import create_engine, text

from api.common.config.setting import get_common_key, get_db_samsungfire_key
from api.common.util.logger import log_core, setup_logger
from api.core.report_comment.samsungfire import config as C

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


def format_tool(report_option, sql_agent_output):
    """SQL 검색 결과를 문장 단위로 1차 리포트 코멘트 포맷팅"""
    prev_day_prefix = report_option.get("prev_day_prefix")
    if not prev_day_prefix:
        Util = C.Util()
        prev_day_prefix = Util.get_prev_day_prefix(
            report_date=report_option["report_date"], report_name=report_option["report_name"]
        )
        logger.warning(f"prev_day_prefix가 report_option에 없어서 재계산: {prev_day_prefix}")
    sys_prompt = get_sys_prompt(report_option["report_name"], step="format_comment")
    sys_prompt_obj = PromptTemplate(template=sys_prompt, input_variables=["prev_day_prefix"])
    prompt_obj = ChatPromptTemplate.from_messages(
        [
            SystemMessagePromptTemplate(prompt=sys_prompt_obj),
            ("human", "{input}"),
        ]
    )

    formatted_agent_result = f"\n#UserInput:\n {str(sql_agent_output)} \n\n#Output: "

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    format_llm = init_chat_model("openai:gpt-5.1", openai_api_key=openai_api_key)
    response = format_llm.invoke(
        prompt_obj.format_messages(input=formatted_agent_result, prev_day_prefix=prev_day_prefix)
    )
    return response.content


@log_core("report_comment")
def organize_tool(report_option, sql_agent_result):
    """1차 포맷팅 결과를 취합해 최종 리포트 코멘트 포맷팅"""
    prev_day_prefix = report_option.get("prev_day_prefix", "전일")

    sys_prompt = get_sys_prompt(report_option["report_name"], step="organize_comment")
    sys_prompt_obj = PromptTemplate(template=sys_prompt, input_variables=["prev_day_prefix"])
    prompt_obj = ChatPromptTemplate.from_messages(
        [
            SystemMessagePromptTemplate(prompt=sys_prompt_obj),
            ("human", "{input}"),
        ]
    )

    formatted_agent_result = f"\n#UserInput:\n{str(sql_agent_result)}\n\n#Output:"

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    organize_llm = init_chat_model("openai:gpt-5.1", openai_api_key=openai_api_key)
    response = organize_llm.invoke(
        prompt_obj.format_messages(input=formatted_agent_result, prev_day_prefix=prev_day_prefix)
    )
    organize_tool_result = response.content.replace("▶", "▶\ufe0e")
    return organize_tool_result


@log_core("report_comment")
def execute_sql_agent(agent_inputs: dict, report_option: dict):
    """SQL 에이전트로 데이터 검색 및 format_tool()로 1차 리포트 코멘트 포맷팅 수행"""
    engine = get_engine()
    db = SQLDatabase(engine)

    # 날짜 표현 사전 계산 (모든 스레드에서 동일한 값 사용)
    Util = C.Util()
    prev_day_prefix = Util.get_prev_day_prefix(
        report_date=report_option["report_date"], report_name=report_option["report_name"]
    )
    logger.info(f"리포트 날짜 표기: {prev_day_prefix}")
    report_option["prev_day_prefix"] = prev_day_prefix

    sql_agent_result = {key: [None] * len(agent_inputs[key]) for key in agent_inputs.keys()}
    sys_prompt = get_sys_prompt(report_option["report_name"], step="execute_sql")
    sys_prompt_obj = PromptTemplate(template=sys_prompt, input_variables=["report_name", "report_date"])

    prompt_obj = ChatPromptTemplate.from_messages(
        [
            SystemMessagePromptTemplate(prompt=sys_prompt_obj),
            ("human", "{input}"),
            MessagesPlaceholder("agent_scratchpad"),
        ]
    )

    report_date_table = report_option["report_date"]["rd_date"][2:].replace("-", "")

    openai_api_key = get_common_key()["OPENAI_API_KEY"]
    sql_llm = init_chat_model("openai:gpt-5.1", openai_api_key=openai_api_key)
    sql_agent = create_sql_agent(llm=sql_llm, db=db, prompt=prompt_obj, verbose=True, agent_type="openai-tools")

    def process_input(category, index, agent_input):
        formatted_agent_input = f"\n#UserInput:\n{str(agent_input)}\n\n#Output:"
        max_attempts = 5
        attempts = 0
        output = "None"
        while attempts < max_attempts and output == "None":
            try:
                response = sql_agent.invoke(
                    {
                        "input": formatted_agent_input,
                        "report_name": report_option["report_name"].lower(),
                        "report_date": report_date_table,
                    }
                )
                output = format_tool(report_option, response["output"])
                if output != "None":
                    break
            except openai.APIError as e:
                logger.warning(f"OpenAI API Error (input: {agent_input}): {e}. Retry ({attempts + 1}/{max_attempts})")
                time.sleep(2**attempts)
            except Exception as e:
                logger.error(f"Unexpected Error (input: {agent_input}): {e}. Retry ({attempts + 1}/{max_attempts})")
                time.sleep(1)
            finally:
                attempts += 1

        logger.info(f"\n입력: {agent_input} SQL 에이전트 응답: {output} (시도 횟수: {attempts}/{max_attempts})\n")
        return category, index, output

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = []
        for category, agent_input_list in agent_inputs.items():
            for index, agent_input in enumerate(agent_input_list):
                futures.append(executor.submit(process_input, category, index, agent_input))
                time.sleep(1)

        for future in concurrent.futures.as_completed(futures):
            category, index, output = future.result()
            sql_agent_result[category][index] = output

    return [sql_agent_result]


@log_core("report_comment")
def check_table_exist(report_option):
    """DB에 리포트 작성에 필요한 테이블이 존재하는 지 확인"""
    engine = get_engine()
    db = SQLDatabase(engine)
    report_date_table = report_option["report_date"]["rd_date"][2:].replace("-", "")
    table_prefix = f"samsungfire_{report_option['report_name'].lower()}_{report_date_table}"
    logger.info(f"테이블 목록: {str(db.get_usable_table_names())}")
    MAX_RETRIES = 5
    RETRY_DELAY = 3

    for attempt in range(MAX_RETRIES):
        db._metadata.reflect(bind=db._engine)
        existing_tables = db.get_usable_table_names()
        matched_tables = [t for t in existing_tables if t.startswith(table_prefix)]
        if matched_tables:
            logger.info(f"테이블 확인 완료: {matched_tables}")
            return

        logger.info(f"테이블을 찾을 수 없습니다. 재시도 중: {attempt+1}/{MAX_RETRIES}")
        time.sleep(RETRY_DELAY)
    raise HTTPException(status_code=500, detail="테이블을 찾을 수 없습니다.")
