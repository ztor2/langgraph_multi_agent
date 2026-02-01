import datetime
import glob
import logging
import os

import pandas as pd
from sqlalchemy import text

from api.common.error.exception import BadRequestError, ServerError
from api.common.util.dropbox import download
from api.core.report_comment.samsunglife import config as C

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def data_upload(rd_date):
    try:
        date = datetime.datetime.strptime(rd_date, "%Y-%m-%d")
        date_format = date.strftime("%y%m%d")
        dropbox_path = os.path.join(C.Path.DROPBOX_PATH, date.strftime("%y.%m"), date.strftime("%y%m%d"))
        dropbox_path = dropbox_path + f"/(매드업)삼성생명_데일리리포트_{date_format}_fin.xlsx"
        os.makedirs(C.Path.DATA_PATH, exist_ok=True)
        local_dir_path = C.Path.DATA_PATH
        for file in glob.glob(local_dir_path + "/*"):
            os.remove(file)

        local_file_path = os.path.join(C.Path.DATA_PATH, f"samsunglife_{date_format}.xlsx")
        download(path=dropbox_path, dst=local_file_path)
        logging.info(f"데이터 업로드 완료:\nFROM {dropbox_path}\nTO {local_file_path}")
    except Exception as e:
        logging.error(f"데이터 업로드 오류 발생: {str(e)}")
        raise ServerError(e)


def data_read(rd_date):

    data_upload(rd_date)

    try:
        date = datetime.datetime.strptime(rd_date, "%Y-%m-%d")
        date_format = date.strftime("%y%m%d")
        local_file_path = os.path.join(C.Path.DATA_PATH, f"samsunglife_{date_format}.xlsx")
        df = pd.read_excel(local_file_path, sheet_name="RD")
        logging.info(f"samsunglife_{date_format}.xlsx의 RD 시트 데이터 읽기 완료")
        return df
    except Exception as e:
        logging.error(f"데이터 읽기 오류 발생: {str(e)}")
        raise ServerError(e)


def data_prep(report_date):

    rd_date = report_date["rd_date"]
    df = data_read(rd_date)

    if df is None or df.empty:
        raise BadRequestError("데이터가 존재하지 않습니다.")
    logging.info(f"데이터 정제 시작")

    rename_filter = C.Col.USECOL_RENAME
    stat_col = C.Col.STAT_COL
    index_col_sa = C.Col.INDEX_COL_SA
    index_col_bs = C.Col.INDEX_COL_BS
    index_col_da = C.Col.INDEX_COL_DA
    index_col_da_ad = C.Col.INDEX_COL_DA_AD
    index_col_jh = C.Col.INDEX_COL_JH
    metric_formula_sa = C.Metric.FORMULA_SA
    metric_formula_bs = C.Metric.FORMULA_BS
    metric_formula_da = C.Metric.FORMULA_DA
    rd_date_format = rd_date[2:].replace("-", "")
    cur_start, cur_end, pre_start, pre_end = (
        report_date["cur_start"],
        report_date["cur_end"],
        report_date["pre_start"],
        report_date["pre_end"],
    )

    prep_data = df[rename_filter.keys()].rename(columns=rename_filter)
    prep_data["date"] = pd.to_datetime(prep_data["date"], errors="coerce")
    prep_data["date"] = prep_data["date"].dt.floor("D")

    month_start = pd.to_datetime(cur_end).replace(day=1)

    SA_cur = prep_data[
        (prep_data["ad_type"] == "SA") & (prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end)
    ]
    SA_pre = prep_data[
        (prep_data["ad_type"] == "SA") & (prep_data["date"] >= pre_start) & (prep_data["date"] <= pre_end)
    ]
    BS_cur = prep_data[
        (prep_data["ad_type"] == "BS") & (prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end)
    ]
    BS_pre = prep_data[
        (prep_data["ad_type"] == "BS") & (prep_data["date"] >= pre_start) & (prep_data["date"] <= pre_end)
    ]
    DA_acc = prep_data[
        (prep_data["ad_type"] == "DA") & (prep_data["date"] >= month_start) & (prep_data["date"] <= cur_end)
    ]
    DA_cur = prep_data[
        (prep_data["ad_type"] == "DA") & (prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end)
    ]
    DA_pre = prep_data[
        (prep_data["ad_type"] == "DA") & (prep_data["date"] >= pre_start) & (prep_data["date"] <= pre_end)
    ]
    JH_df = prep_data[
        (prep_data["ad_type"] == "JH") & (prep_data["date"] >= cur_start) & (prep_data["date"] <= cur_end)
    ]

    DA_acc[stat_col] = DA_acc[stat_col].astype(float)
    SA_cur[stat_col] = SA_cur[stat_col].astype(float)
    SA_pre[stat_col] = SA_pre[stat_col].astype(float)
    BS_cur[stat_col] = BS_cur[stat_col].astype(float)
    BS_pre[stat_col] = BS_pre[stat_col].astype(float)
    DA_cur[stat_col] = DA_cur[stat_col].astype(float)
    DA_pre[stat_col] = DA_pre[stat_col].astype(float)
    JH_df[stat_col] = JH_df[stat_col].astype(float)

    SA_cur_pivot = SA_cur.groupby(index_col_sa)[stat_col].sum().reset_index()
    SA_pre_pivot = SA_pre.groupby(index_col_sa)[stat_col].sum().reset_index()
    for col in stat_col:
        SA_pre_pivot = SA_pre_pivot.rename(columns={col: f"pre_{col}"})
    SA_merge_pivot = SA_pre_pivot.merge(SA_cur_pivot, on=index_col_sa, how="outer")
    for metric, formula in metric_formula_sa.items():
        SA_merge_pivot[metric] = SA_merge_pivot.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)

    BS_cur_pivot = BS_cur.groupby(index_col_bs)[stat_col].sum().reset_index()
    BS_pre_pivot = BS_pre.groupby(index_col_bs)[stat_col].sum().reset_index()
    for col in stat_col:
        BS_pre_pivot = BS_pre_pivot.rename(columns={col: f"pre_{col}"})
    BS_merge_pivot = BS_pre_pivot.merge(BS_cur_pivot, on=index_col_bs, how="outer")
    for metric, formula in metric_formula_bs.items():
        BS_merge_pivot[metric] = BS_merge_pivot.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)

    DA_acc_pivot = DA_acc.groupby(index_col_da)[stat_col].sum().reset_index()

    DA_cur_pivot = DA_cur.groupby(index_col_da)[stat_col].sum().reset_index()
    DA_pre_pivot = DA_pre.groupby(index_col_da)[stat_col].sum().reset_index()
    for col in stat_col:
        DA_pre_pivot = DA_pre_pivot.rename(columns={col: f"pre_{col}"})
    DA_merge_pivot = DA_pre_pivot.merge(DA_cur_pivot, on=index_col_da, how="outer")
    for metric, formula in metric_formula_da.items():
        DA_merge_pivot[metric] = DA_merge_pivot.apply(lambda row: C.Util.apply_formula(row, formula), axis=1)

    DA_ad_pivot = DA_cur.groupby(index_col_da_ad)[stat_col].sum().reset_index()

    JH_pivot = JH_df.groupby(index_col_jh)[stat_col].sum().reset_index()

    tables = {
        "sa": SA_merge_pivot,
        "bs": BS_merge_pivot,
        "da": DA_merge_pivot,
        "da_acc": DA_acc_pivot,
        "da_ad": DA_ad_pivot,
        "jh": JH_pivot,
    }

    for name, table in tables.items():
        table_name = f"samsunglife_{name}_{rd_date_format}"
        cdate = datetime.datetime.now() + datetime.timedelta(hours=9)
        try:
            engine = C.Util.get_engine()
            with engine.begin() as c:
                table.to_sql(table_name, engine, if_exists="replace", index=False)
                c.execute(
                    text(
                        """INSERT INTO table_metadata (table_name, cdate) VALUES (:table_name, :cdate)
                               ON CONFLICT (table_name) DO UPDATE SET cdate = EXCLUDED.cdate
                               """
                    ),
                    {"table_name": table_name, "cdate": cdate.replace(microsecond=0)},
                )
            logging.info(f"{table_name} 테이블 생성 완료")
        except Exception as e:
            logging.error(f"데이터베이스 적재 오류 발생: {str(e)}")
            raise ServerError(e)

    logging.info(f"삼성생명 {rd_date} 일자 리포트 데이터 전처리 완료")
    return tables
