import io
import os
import re
from typing import Optional

import cv2
import numpy as np
import pandas as pd
from fastapi import UploadFile
from pdf2image import convert_from_bytes
from slack_sdk import WebClient

from api.common.config.setting import get_slack_key
from api.common.error.exception import BadRequestError, NotFoundError, ServerError
from api.common.util.image import convert_file_to_s3_url
from api.common.util.logger import log_core, setup_logger
from api.common.util.spreadsheet import get_or_create_worksheet, update_worksheet_with_dataframe
from api.common.util.url import fetch_url_content
from api.core.provider.chat import chat_completion

logger = setup_logger(name=__name__)


@log_core("document_processing")
async def get_text_from_pdf_with_agent(
    file_buffer: io.BytesIO,
    excluded_texts: Optional[list] = None,
    section_separator: str = None,
    exclude_option: str = None,
    file_name: str = None,
) -> Optional[list]:
    """
    PDF 파일에서 페이지를 이미지로 변환하고, AI 에이전트를 이용해 텍스트를 추출합니다.

    Args:
        file_buffer: PDF 파일 버퍼
        excluded_texts: 제외할 텍스트 리스트
        section_separator: 섹션을 나누는 기준 문구 (기본값: 줄바꿈)
        exclude_option: 제외할 페이지 옵션 ("first", "last", "both", "none"). 기본값: "last"
        file_name: 파일명 (기본값: None)
    """

    try:
        pdf_binary_content = file_buffer.getvalue()
        images = convert_from_bytes(pdf_binary_content)

        # 파일명 처리
        if file_name:
            file_base = os.path.splitext(file_name)[0]
        else:
            file_base = "uploaded_file"

        # 특수문자 제거 및 안전한 파일명 생성
        safe_file_base = re.sub(r"[^\w\-_.]", "_", file_base)

        if len(images) <= 2:
            return []

        # 페이지 범위 결정
        if exclude_option is not None and isinstance(exclude_option, str):
            if exclude_option == "first":
                images_to_process = images[1:]
            elif exclude_option == "last":
                images_to_process = images[:-1]
            elif exclude_option == "both":
                images_to_process = images[1:-1]
            else:
                # exclude_option이 유효하지 않은 값인 경우 모든 페이지 처리
                images_to_process = images
        else:
            images_to_process = images

        result = []

        # 페이지 번호 계산 함수
        def get_page_number(index: int, exclude_option: str) -> int:
            if exclude_option == "first":
                return index + 2
            elif exclude_option == "last":
                return index + 1
            elif exclude_option == "both":
                return index + 2
            else:
                return index + 1

        for i, image in enumerate(images_to_process):
            # 실제 페이지 번호 계산 (1부터 시작)
            page_num = get_page_number(i, exclude_option) if exclude_option else i + 1

            logger.info(f"Processing page {page_num}")

            # 이미지 처리
            img_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            is_success, buffer = cv2.imencode(".png", img_np)

            if not is_success:
                logger.error(f"Page {page_num}: Failed to encode image")
                continue

            img_bytes = buffer.tobytes()

            # S3 업로드 처리
            try:
                image_buffer = io.BytesIO(img_bytes)
                upload_file = UploadFile(filename=f"{safe_file_base}_page{page_num}.png", file=image_buffer)

                s3_url = await convert_file_to_s3_url(
                    file=upload_file, s3_dir="generative/images/document_processing/pdf_extraction"
                )
                logger.info(f"Page {page_num}: Image upload completed")
            except Exception as upload_error:
                logger.error(f"Page {page_num}: S3 upload failed - {upload_error}")
                continue

            user_message = "이 이미지에 보이는 텍스트만 모두 추출해서 보여줘. 설명이나 해석 없이 텍스트만 출력해줘. 로고나 사진 등 텍스트가 아닌 것은 제외해줘."
            page_text_response = await chat_completion(user_message=user_message, image_input=s3_url, model="gpt-4.1")
            page_text = page_text_response.content

            # 텍스트 추출 실패 체크
            if not page_text or not page_text.strip():
                logger.warning(f"Page {page_num}: No text extracted from image")
                continue

            # 제외 텍스트 처리 (None 안전 처리)
            if excluded_texts is not None and isinstance(excluded_texts, list):
                # None 값들을 필터링하고 유효한 문자열만 사용
                valid_excluded_texts = [
                    text for text in excluded_texts if text is not None and isinstance(text, str) and text.strip()
                ]
                if valid_excluded_texts:
                    page_text = re.sub(
                        "|".join(map(re.escape, valid_excluded_texts)), "", page_text, flags=re.IGNORECASE
                    )

            # section_separator를 기준으로 섹션 분리 (None 안전 처리)
            if section_separator is not None and isinstance(section_separator, str) and section_separator.strip():
                sections = [section.strip() for section in page_text.split(section_separator) if section.strip()]
                # 각 섹션의 마지막에 구분자 추가 (마지막 섹션 제외)
                if sections:
                    sections = [section + section_separator for section in sections[:-1]] + [sections[-1]]
                else:
                    sections = []
            else:
                # section_separator가 None이거나 빈 문자열인 경우 전체 텍스트를 하나의 섹션으로 처리
                sections = [page_text.strip()] if page_text.strip() else []

            # 섹션이 있는 경우 각 섹션별로 번호 부여
            if sections:
                for section_num, section_text in enumerate(sections, 1):
                    result.append(
                        {
                            "page_number": page_num,
                            "section_number": section_num,
                            "text": section_text,
                            "page_image_s3_url": s3_url,
                        }
                    )
            else:
                # 섹션이 없는 경우 전체 텍스트를 하나의 섹션으로 처리
                result.append(
                    {
                        "page_number": page_num,
                        "section_number": 1,
                        "text": page_text,
                        "page_image_s3_url": s3_url,
                    }
                )

        logger.info(f"Successfully extracted {len(result)} text sections")

        return result
    except Exception as e:
        logger.error(f"Error occurred during text extraction: {e}")
        raise ServerError(f"Text extraction failed: {str(e)}")


def _send_error_message(client, channel_id, thread_ts, spreadsheet_path, error_type="general"):
    """에러 메시지를 전송하는 공통 함수"""
    if error_type == "spreadsheet":
        error_message = (
            f"*구글 스프레드시트 관련 오류가 발생했어요*\n\n"
            f"스프레드시트 경로 : {spreadsheet_path}\n\n"
            f"입력하신 스프레드시트 URL이 유효한지 확인해 주세요\n또한, 아래 서비스 계정이 스프레드시트에 편집자로 등록되어 있는지도 함께 확인해 주세요\n\n"
            f"서비스 계정 : gen-ai@dataconsulting-imagen2-test.iam.gserviceaccount.com"
        )
    else:
        error_message = (
            f"*PDF 파일 처리 중 문제가 발생했어요*\n\n"
            f"스프레드시트 경로 : {spreadsheet_path}\n"
            f"데이터컨설팅팀에 문의해 주시면 도와드릴게요"
        )

    client.chat_postMessage(
        channel=channel_id,
        thread_ts=thread_ts,
        text=error_message,
    )


@log_core("document_processing")
async def document_processing_agent(
    file_info_list: list,
    spreadsheet_path: str,
    sheet_name: str,
    channel_id: str,
    thread_ts: str,
    section_separator: str = None,
    exclude_option: str = None,
    excluded_texts: Optional[list] = None,
) -> Optional[pd.DataFrame]:
    """업로드된 PDF 파일들을 텍스트로 변환하여 구글 스프레드시트에 저장"""

    client = WebClient(token=get_slack_key()["SLACK_TOKEN"])

    logger.info(f"Starting document_processing_agent with {len(file_info_list)} files")
    logger.info(
        f"Parameters: spreadsheet_path={spreadsheet_path}, sheet_name={sheet_name}, channel_id={channel_id}, thread_ts={thread_ts}"
    )

    try:
        # 스프레드시트 경로에서 키 추출
        spreadsheet_key_match = re.search(r"/d/([a-zA-Z0-9-_]+)", spreadsheet_path)
        if not spreadsheet_key_match:
            raise BadRequestError(f"Invalid Google spreadsheet URL: {spreadsheet_path}")

        spreadsheet_key = spreadsheet_key_match.group(1)

        # 처리 시작 메시지 전송
        client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text=f"첨부된 파일들을 순차적으로 텍스트로 바꾸고 있어요\n곧 정리된 결과를 보여드릴게요. 잠시만 기다려주세요 🙌",
        )

        # 구글 시트에서 기존 데이터 읽기 (시트명을 시트 이름으로 사용)
        worksheet = get_or_create_worksheet(spreadsheet_key, sheet_name)
        existing_data = worksheet.get_all_records()
        existing_df = pd.DataFrame(existing_data)

        # 빈 DataFrame이거나 컬럼이 다른 경우 기본 컬럼으로 설정
        expected_columns = ["시트명", "파일명", "페이지 번호", "섹션 번호", "텍스트", "페이지 이미지 S3 URL"]

        if existing_df.empty or len(existing_df.columns) == 0:
            # 완전히 빈 경우 기본 컬럼으로 새 DataFrame 생성
            existing_df = pd.DataFrame(columns=expected_columns)
        elif list(existing_df.columns) != expected_columns:
            # 컬럼명이 다른 경우 기존 데이터를 유지하면서 컬럼명만 변경
            if len(existing_df.columns) == len(expected_columns):
                existing_df.columns = expected_columns
            else:
                # 컬럼 수가 다르면 기본 컬럼으로 새 DataFrame 생성
                existing_df = pd.DataFrame(columns=expected_columns)

        result_df = existing_df
        total_processed_files = 0
        total_processed_items = 0

        # 각 파일을 순차적으로 처리
        for i, file_info in enumerate(file_info_list, 1):
            file_name = file_info["file_name"]
            url_private = file_info["url_private"]

            logger.info(f"Processing file {i}/{len(file_info_list)}: {file_name}")

            try:
                # 파일 다운로드
                file_content = await fetch_url_content(url_private, "binary")

                if not isinstance(file_content, bytes):
                    raise NotFoundError(f"Failed to download file: {file_name}")

                file_buffer = io.BytesIO(file_content)

                try:
                    # 설정값 로깅
                    logger.info(
                        f"Processing file: {file_name} | Section separator: {section_separator} | Exclude option: {exclude_option} | Excluded texts: {excluded_texts}"
                    )

                    # Agent 처리
                    page_texts = await get_text_from_pdf_with_agent(
                        file_buffer,
                        section_separator=section_separator,
                        exclude_option=exclude_option,
                        excluded_texts=excluded_texts,
                        file_name=file_name,
                    )

                    if not page_texts:
                        # 페이지 텍스트가 없는 경우 (2페이지 이하 파일 또는 텍스트 추출 실패)
                        client.chat_postMessage(
                            channel=channel_id,
                            thread_ts=thread_ts,
                            text=f"⚠️ *파일 {i}/{len(file_info_list)} 처리 완료*\n파일명: {file_name}\n처리 결과 추출 텍스트가 없어요",
                        )
                        continue

                    # 새로운 데이터 처리
                    new_df = pd.DataFrame(page_texts)
                    new_df["file_name"] = file_name
                    new_df["sheet_name"] = sheet_name
                    new_df = new_df[
                        ["sheet_name", "file_name", "page_number", "section_number", "text", "page_image_s3_url"]
                    ]
                    new_df.columns = ["시트명", "파일명", "페이지 번호", "섹션 번호", "텍스트", "페이지 이미지 S3 URL"]

                    # 기존 데이터와 새로운 데이터 합치기
                    result_df = pd.concat([result_df, new_df], ignore_index=True)

                    total_processed_files += 1
                    total_processed_items += len(new_df)

                finally:
                    file_buffer.close()

            except Exception as e:
                logger.error(f"Error processing file {i}/{len(file_info_list)}: {file_name} - {str(e)}")
                client.chat_postMessage(
                    channel=channel_id,
                    thread_ts=thread_ts,
                    text=f"❌ *파일 {i}/{len(file_info_list)} 처리 실패*\n파일명: {file_name}\n파일을 다시 확인해 주세요",
                )

        # 모든 파일 처리 완료 후 시트 업데이트
        if total_processed_files > 0:
            update_worksheet_with_dataframe(worksheet, result_df)

            # 최종 성공 메시지 전송
            success_message = (
                f"✅ 모든 PDF 파일 변환이 완료됐어요!\n아래 시트에서 변환된 내용을 확인해보세요\n\n"
                f"처리된 파일: {total_processed_files}/{len(file_info_list)}개\n"
                f"총 추가된 데이터: {total_processed_items}개 항목\n"
                f"시트명: {sheet_name}\n"
                f"스프레드시트: {spreadsheet_path}"
            )

            client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text=success_message,
            )

            return result_df
        else:
            client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text=f"⚠️ *PDF 파일 변환 완료*\n\n처리할 수 있는 파일이 없어요\n스프레드시트: {spreadsheet_path}",
            )
            return existing_df if len(existing_df) > 0 else None

    except BadRequestError as e:
        # 구글 스프레드시트 URL 검증 실패만 BadRequestError로 처리
        if "Invalid Google spreadsheet URL" in str(e):
            _send_error_message(client, channel_id, thread_ts, spreadsheet_path, "spreadsheet")
        else:
            _send_error_message(client, channel_id, thread_ts, spreadsheet_path, "general")
        raise
    except NotFoundError as e:
        logger.error(f"Not found error during PDF file processing: {str(e)}")
        _send_error_message(client, channel_id, thread_ts, spreadsheet_path, "general")
        raise
    except ServerError as e:
        logger.error(f"Internal server error during PDF file processing: {str(e)}")

        # 구글 스프레드시트 관련 에러인지 확인
        if any(keyword in str(e).lower() for keyword in ["worksheet", "gspread", "google sheets", "spreadsheet"]):
            _send_error_message(client, channel_id, thread_ts, spreadsheet_path, "spreadsheet")
        else:
            _send_error_message(client, channel_id, thread_ts, spreadsheet_path, "general")
        raise
    except Exception as e:
        logger.error(f"Unexpected error during PDF file processing: {str(e)}")
        raise
