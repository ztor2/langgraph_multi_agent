import os
import time

import boto3
import pandas as pd

from api.common.config.constant import DEFAULT_REGION
from api.common.util.file import get_tmp_path

DEFAULT_S3_PRIVATE_BUCKET = "data-consulting-private"
DEFAULT_S3_PUBLIC_BUCKET = "data-consulting-public"


# 1000행 이상의 결과값 추출 하는 경우 활용
def fetchall_athena(database, query, source="result"):
    session = boto3.Session()
    client = session.client(service_name="athena", region_name=DEFAULT_REGION)

    query_id = client.start_query_execution(
        QueryString=query,
        QueryExecutionContext={"Database": database},
        ResultConfiguration={"OutputLocation": "s3://data-consulting-private/Unsaved/"},
    )["QueryExecutionId"]

    try:
        query_status = None
        while query_status == "QUEUED" or query_status == "RUNNING" or query_status is None:
            query_status = client.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"]["State"]
            if query_status == "FAILED" or query_status == "CANCELLED":
                raise Exception('Athena query with the string "{}" failed or was cancelled'.format(query))
            time.sleep(10)

        if source == "s3":
            s3_path = f"Unsaved/{query_id}.csv"

            tmp_path = get_tmp_path() + f"/athena/"
            os.makedirs(tmp_path, exist_ok=True)

            f_path = s3_download_file(
                s3_path=s3_path,
                s3_bucket=DEFAULT_S3_PRIVATE_BUCKET,
                local_path=tmp_path,
            )
            df = pd.read_csv(f_path, encoding="utf-8-sig")

            os.remove(f_path)

        else:
            results_paginator = client.get_paginator("get_query_results")
            results_iter = results_paginator.paginate(QueryExecutionId=query_id, PaginationConfig={"PageSize": 1000})

            data_list = []
            for results_page in results_iter:
                for row in results_page["ResultSet"]["Rows"]:
                    data_list.append(row["Data"])

            column_names = [x["VarCharValue"] for x in data_list[0]]

            results = []
            for datum in data_list[1:]:
                results.append([x["VarCharValue"] if "VarCharValue" in x.keys() else "" for x in datum])

            df = pd.DataFrame(results, columns=column_names)

    except Exception as e:
        return e

    s3_delete_file(s3_path=f"Unsaved/{query_id}.csv", s3_bucket=DEFAULT_S3_PRIVATE_BUCKET)
    s3_delete_file(s3_path=f"Unsaved/{query_id}.csv.metadata", s3_bucket=DEFAULT_S3_PRIVATE_BUCKET)

    return df


def s3_download_file(
    s3_path: str,
    s3_bucket: str,
    local_path: str,
) -> str:
    session = boto3.Session()
    s3 = session.client(service_name="s3", region_name=DEFAULT_REGION)

    if os.path.isdir(get_tmp_path()):
        local_path = local_path.rstrip("/") + "/" + s3_path.split("/")[-1]

    try:
        s3.download_file(s3_bucket, s3_path, local_path)
    except Exception as e:
        raise e
    return local_path


def s3_delete_file(s3_bucket: str, s3_path: str):
    session = boto3.Session()
    s3 = session.client(service_name="s3", region_name=DEFAULT_REGION)
    s3.delete_object(Bucket=s3_bucket, Key=s3_path)
