import json
import os
import time

from fastapi import APIRouter
from slack_sdk import WebClient

from api.common.config.setting import get_config, get_slack_key
from api.common.error.exception import ServerError
from api.common.util.logger import setup_logger
from api.core.report_comment.samsungfire import config as C
from api.core.report_comment.samsungfire import prep
from api.core.report_comment.samsungfire.agent import agent_d1, agent_d4

logger = setup_logger(__name__)
router = APIRouter()


def get_slack_client():
    return WebClient(token=get_slack_key()["SLACK_TOKEN"])


def generate_report_comment(report_option: dict):
    report_date = report_option["report_date"]
    report_name = report_option["report_name"]

    client = get_slack_client()
    response = client.chat_postMessage(
        channel=get_config().LOG_SLACK_CHANNEL, text=f"삼성화재 AI 리포트 코멘트 생성 호출 - {report_name}"
    )
    log_thread_ts = response.get("ts")

    try:
        if report_name == "D4":
            d4_price_dict, d4_price_period = C.load_d4_price()
            C.Col.D4_PRICE = d4_price_dict
            logger.info(f"D4 단가 정보 사전 로드 완료: {len(d4_price_dict)}개 보종 (기준월: {d4_price_period})")
            report_option["d4_price_period"] = d4_price_period

        prep.data_prep(report_name=report_name, report_date=report_date)

        if report_name in {"D1_10", "D1_15"}:
            prep.construct_agent_inputs_prompt(report_name=report_name)
        agent_inputs_path = os.path.join(C.Path.PROMPTS_PATH, f"{report_name}", f"{report_name}_agent_inputs.json")
        agent_inputs = json.load(open(agent_inputs_path))

        report_comment = None
        if report_name in {"D1_10", "D1_15"}:
            agent_d1.check_table_exist(report_option=report_option)

            sql_agent_result = agent_d1.execute_sql_agent(agent_inputs=agent_inputs, report_option=report_option)
            time.sleep(5)
            report_comment = agent_d1.organize_tool(report_option=report_option, sql_agent_result=sql_agent_result)

        elif report_name == "D4":
            report_comment = agent_d4.execute_report_agent(agent_inputs=agent_inputs, report_option=report_option)

        client.chat_postMessage(
            channel=report_option["channel_id"],
            thread_ts=report_option["thread_ts"],
            text=f"리포트가 생성되었습니다. \n\n{report_comment}",
        )

        client.chat_postMessage(
            channel=get_config().LOG_SLACK_CHANNEL,
            thread_ts=log_thread_ts,
            text=f"리포트가 생성되었습니다. \n\n{report_comment}",
        )
        return report_comment

    except Exception as e:
        logger.exception(e)
        client.chat_postMessage(
            channel=report_option["channel_id"],
            thread_ts=report_option["thread_ts"],
            text=f"리포트 생성 중 오류가 발생했습니다: \n\n{str(e)}",
        )
        raise ServerError(e)
