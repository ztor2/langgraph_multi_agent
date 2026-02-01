import json

import boto3
from botocore.exceptions import ClientError

from api.common.config.constant import DEFAULT_REGION


def get_all_parameter(parameter_names):
    session = boto3.session.Session()
    client = session.client(service_name="ssm", region_name=DEFAULT_REGION)

    try:
        response = client.get_parameters(Names=parameter_names, WithDecryption=True)

        parameters_dict = {param["Name"]: param["Value"] for param in response["Parameters"]}
        return parameters_dict

    except ClientError as e:
        raise e


def get_parameter_by_key(parameter_name: str) -> str:
    session = boto3.session.Session()
    client = session.client(service_name="ssm", region_name=DEFAULT_REGION)
    try:
        response = client.get_parameter(Name=parameter_name, WithDecryption=True)

        return response["Parameter"]["Value"]

    except ClientError as e:
        raise e


def get_parameter_by_key_dict(parameter_name: str) -> dict:
    session = boto3.session.Session()
    client = session.client(service_name="ssm", region_name=DEFAULT_REGION)
    try:
        response = client.get_parameter(Name=parameter_name, WithDecryption=True)

        key = response["Parameter"]["Value"]
        key_dict = json.loads(key)

        if isinstance(key_dict, dict):
            return key_dict
        else:
            return response["Parameter"]["Value"]

    except ClientError as e:
        raise e


def update_parameter_value(parameter_name: str, new_value: str):
    session = boto3.session.Session()
    client = session.client(service_name="ssm", region_name=DEFAULT_REGION)
    try:
        client.put_parameter(Name=parameter_name, Value=new_value, Type="String", Overwrite=True)  # 기존 값 덮어쓰기
    except ClientError as e:
        raise e
