from functools import lru_cache
from typing import Any, Dict, List

import gspread
import pandas as pd
from fastapi import HTTPException
from google.oauth2.service_account import Credentials
from gspread.worksheet import Worksheet

from api.common.config.setting import get_google_auth_key


@lru_cache(maxsize=1)
def get_gspread_client() -> gspread.Client:
    """
    Get or create a cached Google Sheets client.
    Returns:
        gspread.Client: Authenticated Google Sheets client
    Raises:
        Exception: If authentication fails
    """
    try:
        _info = get_google_auth_key()
        credentials = Credentials.from_service_account_info(
            _info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        return gspread.Client(credentials)
    except Exception as e:
        raise Exception(f"Failed to create Google Sheets client: {str(e)}")


def get_worksheet(spreadsheet_key: str, worksheet_name: str) -> gspread.Worksheet:
    """
    Get a specific worksheet from a Google Spreadsheet.
    Args:
        spreadsheet_key (str): The key of the spreadsheet (from the URL)
        worksheet_name (str): Name of the worksheet to access
    Returns:
        gspread.Worksheet: The requested worksheet
    Raises:
        HTTPException: If worksheet or spreadsheet is not found
    """
    try:
        gc = get_gspread_client()
        sheet = gc.open_by_key(spreadsheet_key)
        return sheet.worksheet(worksheet_name)
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Worksheet not found: {str(e)}")


def read_worksheet(
    spreadsheet_key: str, worksheet_name: str, as_dict: bool = True
) -> List[Dict[str, Any]] | List[List[Any]]:
    """
    Read all data from a worksheet.
    Args:
        spreadsheet_key (str): The key of the spreadsheet
        worksheet_name (str): Name of the worksheet to read
        as_dict (bool): If True, returns list of dicts with column headers as keys
    Returns:
        List of dictionaries (if as_dict=True) or list of lists (if as_dict=False)
    """
    worksheet = get_worksheet(spreadsheet_key, worksheet_name)
    if as_dict:
        return worksheet.get_all_records()
    else:
        return worksheet.get_all_values()


def update_worksheet(
    spreadsheet_key: str,
    worksheet_name: str,
    data: List[List[Any]] | List[Dict[str, Any]],
) -> None:
    """
    Update worksheet with new data.
    Args:
        spreadsheet_key (str): The key of the spreadsheet
        worksheet_name (str): Name of the worksheet to update
        data (List[List[Any]] | List[Dict[str, Any]]): Data to write
    """
    worksheet = get_worksheet(spreadsheet_key, worksheet_name)
    # If data is list of dicts, convert to list of lists with headers
    if data and isinstance(data[0], dict):
        headers = list(data[0].keys())
        values = [headers]
        for row in data:
            values.append([row[header] for header in headers])
    else:
        values = data
    worksheet.clear()
    worksheet.update(values)


def update_worksheet_with_dataframe(
    worksheet: Worksheet,
    df: pd.DataFrame,
) -> None:
    """
    Update worksheet with DataFrame data.
    Args:
        worksheet (Worksheet): The worksheet to update
        df (pd.DataFrame): DataFrame containing the data to update
    Raises:
        Exception: If there's an error updating the worksheet
    """
    try:
        worksheet.clear()
        worksheet.update([df.columns.values.tolist()] + df.values.tolist())
    except Exception as e:
        raise Exception(f"Failed to update worksheet: {str(e)}")


def add_worksheet(spreadsheet_key: str, worksheet_name: str, nrows: int = 1000, ncols: int = 20) -> gspread.Worksheet:
    """
    Create a new worksheet in the specified spreadsheet.
    Args:
        spreadsheet_key (str): The key of the spreadsheet
        worksheet_name (str): Name of the worksheet to create
        nrows (int): Number of rows for new worksheet
        ncols (int): Number of columns for new worksheet
    Returns:
        gspread.Worksheet: The newly created worksheet
    """
    gc = get_gspread_client()
    sheet = gc.open_by_key(spreadsheet_key)
    return sheet.add_worksheet(title=worksheet_name, rows=str(nrows), cols=str(ncols))


def get_or_create_worksheet(
    spreadsheet_key: str, worksheet_name: str, nrows: int = 1000, ncols: int = 20
) -> gspread.Worksheet:
    """
    Get an existing worksheet or create a new one if it doesn't exist.
    Args:
        spreadsheet_key (str): The key of the spreadsheet
        worksheet_name (str): Name of the worksheet to get or create
        nrows (int): Number of rows for new worksheet
        ncols (int): Number of columns for new worksheet
    Returns:
        gspread.Worksheet: The requested or newly created worksheet
    """
    try:
        return get_worksheet(spreadsheet_key, worksheet_name)
    except HTTPException:
        return add_worksheet(spreadsheet_key, worksheet_name, nrows, ncols)
