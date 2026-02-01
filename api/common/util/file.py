import datetime
import os
from pathlib import Path

import pandas as pd
import xlrd
from dateutil import parser


def get_root_directory():
    """data-consulting repository's root directory"""
    return str(Path(__file__).parent.parent.parent.absolute())


def get_tmp_path():
    """tmp directory"""
    root_dir = get_root_directory()
    tmp_path = os.path.join(root_dir, "tmp")
    if not os.path.exists(tmp_path):
        os.makedirs(tmp_path)
    return tmp_path


def slice_to_size(
    text: str,
    max_chars: int | None = None,
    max_bytes: int | None = None,
    ascending: bool = True,
) -> str:
    """
    Slices the given text to a specified maximum number of characters or bytes.

    Args:
        text (str): The input text to be sliced.
        max_chars (int | None, optional): The maximum number of characters the text should have.
            If None, no character limit is applied. Defaults to None.
        max_bytes (int | None, optional): The maximum number of bytes the text should have.
            If None, no byte limit is applied. Defaults to None.
        ascending (bool, optional): If True, slice from the start of the text. Defaults to True.

    Returns:
        str: The sliced text that fits within the specified size limits.
    """
    if max_chars is not None:
        text = text[:max_chars] if ascending else text[-max_chars:]
    if max_bytes is not None:
        text_bytes = text.encode("utf-8")
        text_bytes = text_bytes[:max_bytes] if ascending else text_bytes[-max_bytes:]
        text = text_bytes.decode("utf-8", errors="ignore")
    return text


def get_project_root_by_file(filename):
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / filename).exists():
            return parent
    raise FileNotFoundError(f"{filename} not found")


def find_file_in_parents(filename: str, start_path: Path = None) -> str:
    if start_path is None:
        start_path = Path(__file__).resolve()

    for parent in start_path.parents:
        target_file = parent / filename
        if target_file.exists():
            return str(target_file)
    raise FileNotFoundError(f"'{filename}' not found in any parent directory of {start_path}")


async def get_raw_dst(
    file_path: str,
    sheet_name: str = "",
    date: datetime.datetime | None = None,
    cols: list | None = None,
    date_col: str = "date",
):
    from .dropbox_util import download

    tmp_path = get_tmp_path()
    file_name = file_path.split("/")[-1]
    dst = tmp_path + "/" + file_name
    download(path=file_path, dst=dst)

    if cols is None:
        return dst

    if file_name.split(".")[-1] == "csv":
        df = pd.read_csv(dst, encoding="utf-8-sig")
        df = df[cols]
        if date is not None:
            df[date_col] = df[date_col].apply(pd.to_datetime)
            df = df.loc[(df[date_col].dt.year == date.year) & (df[date_col].dt.month == date.month)].reset_index(
                drop=True
            )
        df.columns = [col.replace(" ", "") for col in df.columns]
        return dst
    elif file_name.split(".")[-1] == "xlsb":
        df = pd.read_excel(dst, sheet_name=sheet_name)
        df = df[cols]
        df.columns = [col.replace(" ", "") for col in df.columns]
        if date is not None:
            df[date_col] = df[date_col].apply(lambda x: xlrd.xldate_as_datetime(x, 0))
            df = df.loc[(df[date_col].dt.year == date.year) & (df[date_col].dt.month == date.month)].reset_index(
                drop=True
            )
        csv_dst = tmp_path + "/" + file_name.split(".")[0] + ".csv"
        df.to_csv(csv_dst, encoding="utf-8-sig", index=False)
        os.remove(dst)
        return csv_dst
    else:
        df = pd.read_excel(dst, sheet_name=sheet_name, engine="openpyxl")
        df = df[cols]
        df.columns = [col.replace(" ", "") for col in df.columns]
        if date is not None:
            df[date_col] = df[date_col].apply(pd.to_datetime)
            df = df.loc[(df[date_col].dt.year == date.year) & (df[date_col].dt.month == date.month)].reset_index(
                drop=True
            )
        csv_dst = tmp_path + "/" + file_name.split(".")[0] + ".csv"
        df.to_csv(csv_dst, encoding="utf-8-sig", index=False)
        os.remove(dst)
        return csv_dst
