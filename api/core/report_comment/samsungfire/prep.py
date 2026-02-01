import datetime
import glob
import json
import os

import pandas as pd
from sqlalchemy import create_engine, text

from api.common.config.setting import get_db_samsungfire_key
from api.common.error.exception import BadRequestError, ServerError
from api.common.util.dropbox import download
from api.common.util.logger import setup_logger
from api.common.util.spreadsheet import read_worksheet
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


def data_upload(report_name, report_date):
    """RD 불러오기"""
    logger.info(f"{report_name} 데이터 업로드 중 ..")

    try:
        if report_name == "D4":
            report_date_format = report_date["rd_date"][2:].replace("-", "")
            dropbox_path = C.Path.D4_DROPBOX_PATH + f"{report_date_format}.xlsx"
            os.makedirs(os.path.join(C.Path.DATA_PATH, report_name), exist_ok=True)
            directory_path = os.path.join(C.Path.DATA_PATH, report_name)

            for file in glob.glob(directory_path + "/*"):
                os.remove(file)
            local_path = os.path.join(C.Path.DATA_PATH, report_name, f"{report_name}_{report_date_format}.xlsx")
            download(path=dropbox_path, dst=local_path)
            logger.info(f"{report_name} 데이터 업로드 완료: \nFROM {dropbox_path}\nTO {local_path}")

        elif report_name in {"D1_10", "D1_15"}:
            rd_date = report_date["rd_date"]
            report_date_format = rd_date[2:].replace("-", "")
            pre_report_date = report_date["pre_start"]
            year, month, day = [i.lstrip("0") for i in rd_date.split("-")]
            prev_year, prev_month, prev_day = [i.lstrip("0") for i in pre_report_date.split("-")]
            hour_q = str(int(report_name.split("_")[1]) - 1).zfill(2)
            time_fillna = "09:50:00" if report_name[-2:] == "10" else "14:50:00"
            index = "goal" if report_name[-2:] == "10" else "cur"
            query = f"""
                SELECT COALESCE(NULLIF(date, ''), '{pre_report_date} {time_fillna}') AS date, hour, owner_id, channel,
                       "광고그룹 id", "키워드", "키워드 id", "디바이스", {index}_rank, {index}_bid
                FROM ( SELECT COALESCE(NULLIF(date, ''), '{pre_report_date} {time_fillna}') AS date, hour, minute, owner_id, channel,
                       "광고그룹 id", "키워드", "키워드 id", "디바이스", {index}_rank, {index}_bid,
                       ROW_NUMBER() OVER (
                       PARTITION BY "키워드 id", "디바이스" ORDER BY date DESC) AS rn
                FROM auto_bid_customized
                WHERE owner_id = 'samsungfire'
                AND year  = '{prev_year}'
                AND month = '{prev_month}'
                AND day   = '{prev_day}'
                AND date_format(date_parse(COALESCE(NULLIF(date, ''), '{pre_report_date} {time_fillna}'), '%Y-%m-%d %H:%i:%s'), '%H') = '{hour_q}'
                ) t1
                WHERE rn = 1
                UNION
                SELECT COALESCE(NULLIF(date, ''), '{rd_date} {time_fillna}') AS date, hour, owner_id, channel,
                       "광고그룹 id", "키워드", "키워드 id", "디바이스", {index}_rank, {index}_bid
                FROM ( SELECT COALESCE(NULLIF(date, ''), '{rd_date} {time_fillna}') AS date, hour, minute, owner_id, channel,
                       "광고그룹 id", "키워드", "키워드 id", "디바이스", {index}_rank, {index}_bid,
                       ROW_NUMBER() OVER (
                       PARTITION BY "키워드 id", "디바이스" ORDER BY date DESC) AS rn
                FROM auto_bid_customized
                WHERE owner_id = 'samsungfire'
                AND year  = '{year}'
                AND month = '{month}'
                AND day   = '{day}'
                AND date_format(date_parse(COALESCE(NULLIF(date, ''), '{rd_date} {time_fillna}'), '%Y-%m-%d %H:%i:%s'), '%H') = '{hour_q}'
                ) t2
                WHERE rn = 1
            """
            logger.info(f"Athena query: {query}")
            os.makedirs(os.path.join(C.Path.DATA_PATH, report_name), exist_ok=True)
            C.Util.fetch_athena(
                query=query,
                athena_db=C.DB.ATHENA_DB,
                athena_result_s3_path=C.DB.ATHENA_QUERY_PATH,
                local_path=os.path.join(C.Path.DATA_PATH, f"{report_name}", f"{report_name}_{report_date_format}.csv"),
            )
            logger.info(f"{report_name} 데이터 업로드 완료")

    except Exception as e:
        logger.exception(f"데이터 업로드 오류 발생: {str(e)}")
        raise ServerError(e)


def data_read(report_name, report_date):
    """내려받은 RD를 데이터프레임으로 불러오기"""
    data_upload(report_name, report_date)
    rd_date = report_date["rd_date"]
    try:
        if report_name == "D4":
            logger.info(f"{report_name} 데이터 읽기 중 ..")
            report_date_format = rd_date[2:].replace("-", "")
            file_path = os.path.join(C.Path.DATA_PATH, report_name, f"{report_name}_{report_date_format}.xlsx")
            df = pd.read_excel(file_path, sheet_name="매체RAW&실적 머징_STEP2", header=1)
            logger.info(f"{report_name} 데이터 읽기 완료")
        elif report_name in {"D1_10", "D1_15"}:
            report_date_format = rd_date[2:].replace("-", "")
            file_path = os.path.join(C.Path.DATA_PATH, report_name, f"{report_name}_{report_date_format}.csv")
            df = pd.read_csv(file_path)
            keyword_id_col = "키워드 id"
            df = C.Util.add_insurance_column(df=df, keyword_id_col=keyword_id_col, report_name=report_name)
            df.to_csv(file_path)
        return df

    except Exception as e:
        logger.exception(f"데이터 읽기 오류 발생: {str(e)}")
        raise ServerError(e)


def data_prep(report_name, report_date):

    rd_date = report_date["rd_date"]
    df = data_read(report_name, report_date)

    if df is None or df.empty:
        raise BadRequestError("데이터가 존재하지 않습니다.")
    logger.info(f"{report_name}_{rd_date} 데이터 정제 시작")

    report_data = {}
    rename_filter = C.Col.USECOL_RENAME.get(report_name, None)
    include_filter = C.Col.INCLUDE.get(report_name, None)
    exclude_filter = C.Col.EXCLUDE.get(report_name, None)
    replace_filter = C.Col.REPLACE.get(report_name, None)
    custom_prep_func = C.Col.CUSTOM_PREP.get(report_name, None)
    index_col_by_depth = C.Col.INDEX_COL_BY_DEPTH.get(report_name, None)
    stat_col = C.Col.STAT_COL.get(report_name, None)

    if report_name == "D4":
        metric_formula = metric_util.get_d4_metric_formulas(C.Col.D4_PRICE)
    elif report_name == "D1_10":
        metric_formula = metric_util.get_d1_10_metric_formulas()
    elif report_name == "D1_15":
        metric_formula = metric_util.get_d1_15_metric_formulas()
    else:
        metric_formula = C.Metric.FORMULA.get(report_name, None)

    Util = C.Util()

    # 컬럼명 표준화
    df_ = df[rename_filter.keys()]
    prep_data = df_.rename(columns=rename_filter)

    # 기간 필터링
    cur_start, cur_end, pre_start, pre_end = (
        report_date["cur_start"],
        report_date["cur_end"],
        report_date["pre_start"],
        report_date["pre_end"],
    )
    prep_data = prep_data.dropna(subset="date")
    prep_data["date"] = pd.to_datetime(prep_data["date"], errors="coerce")
    prep_data["date"] = prep_data["date"].dt.floor("D")
    prep_data = prep_data[
        ((prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end))
        | ((prep_data["date"] >= pre_start) & (prep_data["date"] <= pre_end))
    ]
    logger.info(f"기준 기간: {cur_start} ~ {cur_end} | 비교 기간: {pre_start} ~ {pre_end}")

    # 기본 전처리
    if replace_filter:
        if report_name == "D4":
            prep_data = monitoring_data_filter(df=prep_data, replace_filter=replace_filter, report_name=report_name)
        elif report_name == "D1":
            prep_data.replace(replace_filter, inplace=True)

    if include_filter:
        for col, val in include_filter.items():
            prep_data = prep_data[prep_data[col].isin(val)]
    if exclude_filter:
        for col, val in exclude_filter.items():
            prep_data = prep_data[~prep_data[col].isin(val)]
    if custom_prep_func:
        for col, prep_func in custom_prep_func.items():
            prep_data[col] = prep_data[col].apply(prep_func)
    if report_name == "D4":
        prep_data["media"] = prep_data["category"].apply(lambda x: x.split("_")[0] if isinstance(x, str) else x)
        prep_data["category"] = prep_data["category"].apply(
            lambda x: x.split("_")[1] if isinstance(x, str) and len(x.split("_")) > 1 else x
        )

    # 비교기간, 기준기간 데이터 분리
    cur_data = prep_data[(prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end)]
    pre_data = prep_data[(prep_data["date"] >= pre_start) & (prep_data["date"] <= pre_end)]

    # 중복 방지를 위해 최신 1개 데이터만 선택 (SQL에서 처리되지 않는 경우 대비)
    if report_name in {"D1_10", "D1_15"}:
        # keyword_id + device 조합별로 최신 데이터 1개만 유지
        cur_data = cur_data.sort_values("date", ascending=False).drop_duplicates(
            subset=["keyword_id", "device"], keep="first"
        )
        pre_data = pre_data.sort_values("date", ascending=False).drop_duplicates(
            subset=["keyword_id", "device"], keep="first"
        )

    cur_data = cur_data.drop(columns=["date"])
    pre_data = pre_data.drop(columns=["date"])

    # 뎁스별 피벗 테이블 생성
    for depth in index_col_by_depth:
        index_col = index_col_by_depth[depth]

        cur = cur_data.copy()
        pre = pre_data.copy()

        for col in stat_col:
            cur[col] = cur[col].astype(float)
            pre[col] = pre[col].astype(float)

        # D1_10, D1_15: first() 사용 keyword_id별 1개 데이터만 사용 (복수 데이터 방지)
        # D4: 노출수, 클릭수 등은 합계이므로 sum 사용
        if report_name in {"D1_10", "D1_15"}:
            cur_pivot = cur.groupby(index_col)[stat_col].first().reset_index()
            pre_pivot = pre.groupby(index_col)[stat_col].first().reset_index()
        else:  # D4
            cur_pivot = cur.groupby(index_col)[stat_col].sum().reset_index()
            pre_pivot = pre.groupby(index_col)[stat_col].sum().reset_index()

        for col in stat_col:
            pre_pivot = pre_pivot.rename(columns={col: f"pre_{col}"})

        if len(index_col) < 1:
            merge_pivot = pd.concat([cur_pivot, pre_pivot], axis=1)
            merge_pivot[stat_col] = merge_pivot[stat_col].shift(+1)
            merge_pivot = merge_pivot[1:]
        else:
            merge_pivot = pre_pivot.merge(cur_pivot, on=index_col, how="outer")
        merge_pivot = merge_pivot.fillna(0)

        numeric_cols = [
            col
            for col in merge_pivot.columns
            if col not in index_col and pd.api.types.is_numeric_dtype(merge_pivot[col])
        ]
        merge_pivot = merge_pivot[~(merge_pivot[numeric_cols] == 0).all(axis=1)]

        # 지표 계산
        for metric, formula in metric_formula.items():
            merge_pivot[metric] = merge_pivot.apply(formula, axis=1)

        if report_name == "D4":
            merge_pivot[["pre_spend", "spend", "diff_spend"]] = (
                merge_pivot[["pre_spend", "spend", "diff_spend"]].round().astype(int)
            )

        if merge_pivot is None or merge_pivot.empty:
            logger.error(f"데이터 전처리 오류 발생")
            raise BadRequestError("데이터 전처리 중 오류가 발생했습니다.")

        report_date_format = rd_date[2:].replace("-", "")
        table_name = f"samsungfire_{report_name.lower()}_{report_date_format}_{depth.lower()}"
        cdate = datetime.datetime.now() + datetime.timedelta(hours=9)
        try:
            engine = get_engine()
            with engine.begin() as c:
                merge_pivot.to_sql(table_name, engine, if_exists="replace", index=False)
                c.execute(
                    text(
                        """INSERT INTO table_metadata (table_name, cdate) VALUES (:table_name, :cdate)
                               ON CONFLICT (table_name) DO UPDATE SET cdate = EXCLUDED.cdate
                               """
                    ),
                    {"table_name": table_name, "cdate": cdate.replace(microsecond=0)},
                )
            logger.info(f"{table_name} 테이블 생성 완료")
        except Exception as e:
            logger.exception(f"데이터베이스 적재 오류 발생: {str(e)}")
            raise ServerError(e)

        report_data[depth] = merge_pivot

    logger.info(f"{report_name} {rd_date} 데이터 전처리 완료")
    return report_data


def monitoring_data_filter(df: pd.DataFrame, replace_filter, report_name):
    logger.info("구글 시트에서 모니터링 대상 매체 리스트 가져오는 중...")
    raw_sheet = read_worksheet(
        spreadsheet_key=C.GSheets.SPREADSHEET_KEY.get(report_name),
        worksheet_name=C.GSheets.WORKSHEET_NAME.get(report_name),
        as_dict=True,
    )

    sheet_df = pd.DataFrame(raw_sheet)
    active_rows = sheet_df[sheet_df["상태"] == "TRUE"]
    monitoring_list = active_rows["실적_매체구분"].dropna().unique().tolist()
    category_dict = {}
    for _, row in active_rows.iterrows():
        if pd.notna(row.get("실적_매체구분")) and pd.notna(row.get("매체")) and pd.notna(row.get("그룹")):
            category_key = row["실적_매체구분"]
            category_value = f"{row['매체']}_{row['그룹']}"
            category_dict[category_key] = category_value

    replace_filter["category"] = category_dict
    filtered_df = df[df["category"].isin(monitoring_list)]

    filtered_df.replace(replace_filter, inplace=True)
    return filtered_df


def construct_agent_inputs_prompt(report_name: str):
    """운영팀이 시트에 설정한 키워드 불러와 에이전트에 입력할 프롬프트로 변환"""
    file_name = f"{report_name}_agent_inputs.json"
    file_path = os.path.join(C.Path.PROMPTS_PATH, report_name, file_name)
    cols = C.GSheets.COLUMNS.get(report_name)
    value_cols = [col for col in cols if col not in ("insurance", "report_type")]
    cols_rename = C.GSheets.GSHEET_RENAME.get(report_name)

    raw_sheet = read_worksheet(
        spreadsheet_key=C.GSheets.SPREADSHEET_KEY.get(report_name[:2]),
        worksheet_name=C.GSheets.WORKSHEET_NAME.get(report_name[:2]),
        as_dict=True,
    )
    raw = pd.DataFrame(raw_sheet)
    raw = raw.rename(columns=cols_rename)
    df = raw.loc[:, cols].loc[raw["report_type"] == report_name[:2]].loc[raw["status"] != "FALSE"]

    if report_name in {"D1_10", "D1_15"}:
        result = {str(row["insurance"]): [] for _, row in df.iterrows()}
        for _, row in df.iterrows():
            result[str(row["insurance"])].append({col: str(row[col]) for col in value_cols})

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=4)
    logger.info(f"사용자 프롬프트 생성 완료: {file_path}")
