import pandas as pd
from fastapi import APIRouter, Body, HTTPException, Query, Request

from api.common.error.exception import BadRequestError, ServerError
from api.common.util.spreadsheet import get_worksheet
from api.handler.web.adcopy_review import get_media_review_histories, review_content
from api.handler.web.schema import AdcopyDeleteModel, MediaBadAdCopyModel, MediaGoodAdCopyModel, MediaPrompt

GSPREAD_KEY = "1BZW26nX99ivHeTJMVfePQ7eU6juxFa0WVXxE8-eGwdA"


router = APIRouter()


@router.get("/media-list")
async def _get_media_list_route():
    return {"media_names": [media.name for media in MediaPrompt]}


@router.get("/review-content")
async def _get_review_content_route(campaign: str, textInput: str):
    """Review ad content against all media guidelines

    Args:
        campaign: customer name
        textInput: The ad copy text to review

    Returns:
        dict: Review results for each media type

    Raises:
        HTTPException: If input validation fails or server error occurs
    """
    if not textInput or not textInput.strip():
        raise HTTPException(status_code=400, detail="광고 문구는 비어있을 수 없습니다.")

    try:
        results = {}
        media_names = [media.name for media in MediaPrompt]
        media_review_histories = await get_media_review_histories(campaign, media_names)

        for media in MediaPrompt:
            media_review_example = media_review_histories[media.name] if media.name in media_review_histories else None
            media_review_example_prompt = ""
            if media_review_example:
                media_review_example_prompt += f"""심의 통과된 카피:
        {media_review_example["good_copies"]}
        심의 불합격 광고 카피:
        {media_review_example["bad_copies"]}

            """
            try:
                results[media.name] = review_content(textInput, media.value, media_review_example_prompt)
            except Exception as e:
                results[media.name] = {
                    "result": False,
                    "reason": f"심의 처리 중 오류 발생: {str(e)}",
                    "alternative": "심의 불가",
                }
        return results

    except ValueError as e:
        raise BadRequestError(str(e))
    except Exception as e:
        raise ServerError(f"서버 오류가 발생했습니다: {e}")


@router.get("/media-review-histories", response_model=dict)
async def _get_media_review_histories_route(
    campaign: str, media_list: str = Query(..., description="Comma-separated list of media")
):
    try:
        media_list_array = media_list.split(",")
        return await get_media_review_histories(campaign, media_list_array)
    except HTTPException as he:
        raise he
    except Exception as e:
        raise ServerError(e)


@router.post("/add-good-ad-copy", response_description="add good ad copy", response_model=dict)
async def _post_good_ad_copy(request: Request, good_copy: MediaGoodAdCopyModel = Body(...)):
    try:
        work_sheet = get_worksheet(spreadsheet_key=GSPREAD_KEY, worksheet_name=f"{good_copy.campaign}_매체가이드")
        df = pd.DataFrame(work_sheet.get_all_records())
        col_name = f"{good_copy.media.lower()}_good_adcopy"

        # Find last non-null value index (excluding empty strings)
        last_non_empty_index = df[df[col_name].str.strip().astype(bool)].index.max()

        if pd.isna(last_non_empty_index):
            df.at[0, col_name] = good_copy.adCopy
        else:
            df.at[int(last_non_empty_index) + 1, col_name] = good_copy.adCopy
            # Clear any values after the new entry
            df.loc[int(last_non_empty_index) + 2 :, col_name] = ""

        df.fillna("", inplace=True)
        work_sheet.update([df.columns.values.tolist()] + df.values.tolist())
    except Exception as e:
        raise ServerError(e)

    return {"status": "success"}


@router.post("/add-bad-ad-copy", response_description="add bad ad copy", response_model=dict)
async def _post_bad_ad_copy(request: Request, bad_copy: MediaBadAdCopyModel = Body(...)):
    try:
        work_sheet = get_worksheet(spreadsheet_key=GSPREAD_KEY, worksheet_name=f"{bad_copy.campaign}_매체가이드")
        df = pd.DataFrame(work_sheet.get_all_records())
        col_name = f"{bad_copy.media.lower()}_bad_adcopy"
        col_name_reason = f"{col_name}_reason"

        # Find last non-null value index (excluding empty strings)
        last_non_empty_index = df[df[col_name].str.strip().astype(bool)].index.max()

        if pd.isna(last_non_empty_index):
            df.at[0, col_name] = bad_copy.adCopy
            df.at[0, col_name_reason] = bad_copy.reason
        else:
            df.at[int(last_non_empty_index) + 1, col_name] = bad_copy.adCopy
            df.at[int(last_non_empty_index) + 1, col_name_reason] = bad_copy.reason
            # Clear any values after the new entry
            df.loc[int(last_non_empty_index) + 2 :, col_name] = ""
            df.loc[int(last_non_empty_index) + 2 :, col_name_reason] = ""

        df.fillna("", inplace=True)
        work_sheet.update([df.columns.values.tolist()] + df.values.tolist())
    except Exception as e:
        raise ServerError(e)

    return {"status": "success"}


@router.delete("/delete-good-ad-copy", response_model=dict)
async def _delete_good_copy(request: Request, delete_data: AdcopyDeleteModel = Body(...)):
    try:
        work_sheet = get_worksheet(spreadsheet_key=GSPREAD_KEY, worksheet_name=f"{delete_data.campaign}_매체가이드")

        # Get all records and convert to DataFrame
        df = pd.DataFrame(work_sheet.get_all_records())
        col_name = f"{delete_data.media.lower()}_good_adcopy"
        # Find the index of the copy to delete
        index = df[df[col_name] == delete_data.adCopy].index

        if len(index) == 0:
            raise HTTPException(status_code=404, detail="광고 문구를 찾을 수 없습니다.")

        # Set only the good_adcopy value to empty string at the found index
        df.at[index[0], col_name] = ""

        # Shift up all good_adcopy values below the deleted entry
        good_copies = df[col_name].values
        deleted_idx = index[0]
        good_copies[deleted_idx:-1] = good_copies[deleted_idx + 1 :]
        good_copies[-1] = ""
        df[col_name] = good_copies

        # Clear the worksheet
        work_sheet.clear()

        # Update the worksheet with modified data
        work_sheet.update([df.columns.values.tolist()] + df.values.tolist())

        return {"status": "success", "message": "광고 문구가 삭제되었습니다."}
    except Exception as e:
        raise ServerError(e)


@router.delete("/delete-bad-ad-copy", response_model=dict)
async def _delete_bad_ad_copy(request: Request, delete_data: AdcopyDeleteModel = Body(...)):
    try:
        work_sheet = get_worksheet(spreadsheet_key=GSPREAD_KEY, worksheet_name=f"{delete_data.campaign}_매체가이드")
        df = pd.DataFrame(work_sheet.get_all_records())
        col_name = f"{delete_data.media.lower()}_bad_adcopy"
        col_name_reason = f"{col_name}_reason"

        # Find the index of the copy to delete
        index = df[df[col_name] == delete_data.adCopy].index

        if len(index) == 0:
            raise HTTPException(status_code=404, detail="광고 문구를 찾을 수 없습니다.")

        # Set only the bad_adcopy value to empty string at the found index
        df.at[index[0], col_name] = ""
        df.at[index[0], col_name_reason] = ""

        # Shift up all bad_adcopy values below the deleted entry
        bad_copies = df[col_name].values
        bad_reasons = df[col_name_reason].values
        deleted_idx = index[0]
        bad_copies[deleted_idx:-1] = bad_copies[deleted_idx + 1 :]
        bad_copies[-1] = ""
        bad_reasons[deleted_idx:-1] = bad_reasons[deleted_idx + 1 :]
        bad_reasons[-1] = ""
        df[col_name] = bad_copies
        df[col_name_reason] = bad_reasons

        # Clear the worksheet
        work_sheet.clear()

        # Update the worksheet with modified data
        work_sheet.update([df.columns.values.tolist()] + df.values.tolist())

        return {"status": "success", "message": "광고 문구가 삭제되었습니다."}
    except Exception as e:
        raise ServerError(e)
