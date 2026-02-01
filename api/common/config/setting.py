import os
from dataclasses import dataclass
from functools import cache

from api.common.config.constant import SERVICE
from api.common.util import aws_secret_manager as secret_manager


@dataclass
class BaseConfig:
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "DEV")
    # ENVIRONMENT: str = "PROD"

    # Google Auth Key
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_SECRET_KEY: str = os.getenv("GOOGLE_SECRET_KEY", "")

    # S3 Bucket
    S3_BUCKET: str = "gen-ai-public"

    # Database Key
    DB_COMMON_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/db/common"
    DB_SAMSUNGFIRE_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/db/samsungfire"
    DB_SAMSUNGLIFE_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/db/samsunglife"
    DB_ADCOPY_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/db/adcopy"

    # AI 공통 키
    COMMON_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/common"

    # 구글 Auth Key
    GOOGLE_AUTH_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/google/auth"
    # 구글 GCP Key (Gemini VertexAI)
    GCP_KEY: str = f"{ENVIRONMENT.lower()}/{SERVICE}/gcp/vertexai"

    # Slack Key
    SLACK_KEY: str = f"{ENVIRONMENT.lower()}/gen-ai/slack"


@dataclass
class ProductionConfig(BaseConfig):
    SLACK_BOT_NAME: str = "매도비"
    SLACK_BOT_ID: str = "B06AWB7HJSD"
    SLACK_BOT_USER_ID: str = "U06AHN2ALJW"
    LOG_SLACK_CHANNEL: str = "#gen_ai_notification"
    PAYLOAD_LOG_CHANNEL: str = "#generative_ai_test"
    JIRA_NOTIFICATION_CHANNEL_ID: str = "C0120R2ECNS"  # mkt_data_comm
    JIRA_SLACK_GROUP_DC_CORE: str = "<!subteam^S098JCMHXM5>"  # @dc_core
    JIRA_SLACK_GROUP_DC_FUNCTION: str = "<!subteam^S099065J93N>"  # @dc_function
    DOCS_URL: str = None
    REDOC_URL: str = None
    DOMAIN: str = "gen-ai.madup.com"


@dataclass
class DevelopmentConfig(BaseConfig):
    SLACK_BOT_NAME: str = "개발도비"
    SLACK_BOT_ID: str = "B085EFTR5HR"
    SLACK_BOT_USER_ID: str = "U08502VNREK"
    LOG_SLACK_CHANNEL: str = "#gen_ai_notification"
    PAYLOAD_LOG_CHANNEL: str = "#dev_generative_ai_test"
    JIRA_NOTIFICATION_CHANNEL_ID: str = "C085HKQNPJ8"  # dev_generative_ai_test
    JIRA_SLACK_GROUP_DC_CORE: str = "<!subteam^S098JCMHXM5>"  # @dc_core
    JIRA_SLACK_GROUP_DC_FUNCTION: str = "<!subteam^S099065J93N>"  # @dc_function
    DOCS_URL: str = "/docs"
    REDOC_URL: str = "/redoc"
    DOMAIN: str = "gen-ai-dev.madup.com"


@dataclass
class TestConfig(BaseConfig):
    pass


@cache
def get_config():
    env = BaseConfig().ENVIRONMENT.upper()
    if env == "PROD":
        return ProductionConfig()
    elif env == "DEV":
        return DevelopmentConfig()
    else:
        return TestConfig()


@cache
def get_slack_key():
    return secret_manager.get_secret(get_config().SLACK_KEY)


@cache
def get_db_common_key():
    return secret_manager.get_secret(get_config().DB_COMMON_KEY)


@cache
def get_db_samsungfire_key():
    return secret_manager.get_secret(get_config().DB_SAMSUNGFIRE_KEY)


@cache
def get_db_samsunglife_key():
    return secret_manager.get_secret(get_config().DB_SAMSUNGLIFE_KEY)


@cache
def get_db_adcopy_key():
    return secret_manager.get_secret(get_config().DB_ADCOPY_KEY)


@cache
def get_common_key():
    return secret_manager.get_secret(get_config().COMMON_KEY)


@cache
def get_google_auth_key():
    return secret_manager.get_secret(get_config().GOOGLE_AUTH_KEY)


@cache
def get_gcp_key():
    return secret_manager.get_secret(get_config().GCP_KEY)


def setup_env():
    os.environ["REPLICATE_API_TOKEN"] = get_common_key()["REPLICATE_API_TOKEN"]
    os.environ["WOLFRAM_ALPHA_APPID"] = get_common_key()["WOLFRAM_ALPHA_APPID"]
    os.environ["OPENAI_API_KEY"] = get_common_key()["OPENAI_API_KEY"]
    os.environ["GOOGLE_CLOUD_PROJECT"] = get_gcp_key()["project_id"]
