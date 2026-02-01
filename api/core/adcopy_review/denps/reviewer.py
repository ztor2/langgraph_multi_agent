import io
import os
import re
from typing import Optional, Union

import boto3
import cv2
import numpy as np
import pandas as pd
from pdf2image import convert_from_bytes
from slack_sdk import WebClient

from api.common.config.setting import get_config
from api.common.error.exception import ServerError
from api.common.util.logger import log_core, setup_logger
from api.common.util.spreadsheet import get_or_create_worksheet, update_worksheet_with_dataframe
from api.common.util.upstage_ocr import get_ocr_response_from_binary
from api.common.util.url import fetch_url_content

logger = setup_logger(name=__name__)


@log_core("adcopy_review")
def get_ocr_text_from_pdf(file_path_or_buffer: Union[str, io.BytesIO], s3_resource, s3_bucket) -> Optional[list]:
    """
    PDF 파일에서 OCR을 수행하여 텍스트를 추출합니다.
    첫/마지막 페이지는 제외하고 중간 페이지만 처리합니다.
    page_number는 원본 PDF의 실제 페이지 번호를 그대로 사용합니다.
    각 섹션별로 page_image_s3_url(S3 업로드 이미지 URL)를 포함합니다.
    OCR 인식 오류로 '[건강기능식품 광고]' 앞/뒤 괄호가 일부 누락된 경우도 모두 '[건강기능식품 광고]'로 정규화합니다.
    """
    try:
        logger.info("PDF 파일 읽기 시작")
        if isinstance(file_path_or_buffer, str):
            logger.info(f"파일 경로에서 읽기: {file_path_or_buffer}")
            with open(file_path_or_buffer, "rb") as f:
                pdf_binary_content = f.read()
        else:
            logger.info("BytesIO 버퍼에서 읽기")
            pdf_binary_content = file_path_or_buffer.getvalue()
        logger.info(f"PDF 바이너리 데이터 크기: {len(pdf_binary_content)} bytes")

        logger.info("PDF를 이미지로 변환 시작")
        images = convert_from_bytes(pdf_binary_content)
        logger.info(f"총 {len(images)} 페이지 변환 완료")

        if len(images) <= 2:
            logger.info("2페이지 이하의 PDF는 처리하지 않습니다.")
            return []

        images_to_ocr = images[1:-1]
        start_page_num = 2
        page_texts = []
        logger.info(f"총 {len(images_to_ocr)} 페이지의 OCR 처리 시작...")

        file_name = (
            os.path.basename(file_path_or_buffer) if isinstance(file_path_or_buffer, str) else "uploaded_file.pdf"
        )
        file_base = os.path.splitext(file_name)[0]
        logger.info(f"파일명: {file_name}, 기본명: {file_base}")

        for i, image in enumerate(images_to_ocr):
            page_num = start_page_num + i
            logger.info(f"페이지 {page_num} 처리 시작")

            img_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            _, buffer = cv2.imencode(".png", img_np)
            is_success, buffer2 = cv2.imencode(".png", img_np)
            if not is_success:
                logger.warning(f"페이지 {page_num} 이미지 인코딩 실패. 건너뜁니다.")
                continue
            img_bytes = io.BytesIO(buffer2).getvalue()
            logger.info(f"페이지 {page_num} 이미지 인코딩 완료")

            # 파일명_페이지번호 조합으로 S3 경로 생성 및 업로드, S3 URL만 row에 추가
            s3_file_path = f"generative/images/validators/denfs/{file_base}_page{page_num}.png"
            obj = s3_resource.Object(s3_bucket, s3_file_path)
            s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{s3_file_path}"
            try:
                logger.info(f"페이지 {page_num} S3 업로드 시작")
                obj.load()
                logger.info(f"페이지 {page_num} 이미지가 이미 S3에 존재함")
            except Exception:
                obj.put(Body=img_bytes, ContentType="image/png")
                obj.Acl().put(ACL="public-read")
                logger.info(f"페이지 {page_num} S3 업로드 완료")

            logger.info(f"페이지 {page_num} OCR 처리 시작")
            ocr_response = get_ocr_response_from_binary(img_bytes)
            page_text = ocr_response.get("text", "") or ""
            logger.info(f"페이지 {page_num} OCR 처리 완료: {len(page_text)} 문자")

            # 섹션 텍스트 정규화
            def normalize_ad_section(text):
                return re.sub(r"(\[?\s*건강기능식품\s*광고\s*\]?|건강기능식품\s*광고)", "[건강기능식품 광고]", text)

            page_text = normalize_ad_section(page_text)
            logger.info(f"페이지 {page_num} 텍스트 정규화 완료")

            if "[건강기능식품 광고]" in page_text:
                sections = [s.strip() for s in page_text.split("[건강기능식품 광고]")]
                logger.info(f"페이지 {page_num}에서 {len(sections)}개의 섹션 발견")
                if sections[0]:
                    page_texts.append(
                        {"page_number": page_num, "section_number": 0, "text": sections[0], "page_image_s3_url": s3_url}
                    )
                for section_idx, section_text in enumerate(sections[1:], 1):
                    if section_text:
                        next_section = section_text.find("[건강기능식품 광고]")
                        current_text = section_text[:next_section].strip() if next_section != -1 else section_text
                        if current_text:
                            page_texts.append(
                                {
                                    "page_number": page_num,
                                    "section_number": section_idx,
                                    "text": current_text + " [건강기능식품 광고]",
                                    "page_image_s3_url": s3_url,
                                }
                            )
            else:
                page_texts.append(
                    {
                        "page_number": page_num,
                        "section_number": 0,
                        "text": page_text.strip(),
                        "page_image_s3_url": s3_url,
                    }
                )
            logger.info(f"페이지 {page_num} 처리 완료")

        logger.info(f"모든 페이지 처리 완료. 총 {len(page_texts)}개의 섹션 추출됨")
        return page_texts
    except Exception as e:
        logger.exception(f"OCR 처리 중 오류 발생: {e}")
        return []


@log_core("adcopy_review")
async def process_denps_review_file(
    file_name: str, product_name: str, client: WebClient, channel_id: str, thread_ts: str, url_private: str
) -> Optional[pd.DataFrame]:
    """업로드된 PDF 파일 처리"""
    s3_resource = boto3.resource("s3")
    s3_bucket = get_config().S3_BUCKET

    try:
        # 파일 다운로드
        logger.info(f"파일 다운로드 시작: {file_name}")
        file_content = await fetch_url_content(url_private, "binary")
        if not isinstance(file_content, bytes):
            logger.error("파일 다운로드 실패: 바이너리 데이터가 아님")
            client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text=f"*덴프스 심의필 파일 처리 중 오류가 발생했습니다.*\n\n*파일명:* {file_name}\n*상품명:* {product_name}\n\n파일 다운로드에 실패했습니다.",
            )
            return None
        logger.info(f"파일 다운로드 완료: {len(file_content)} bytes")

        # BytesIO 버퍼 생성
        file_buffer = io.BytesIO(file_content)
        logger.info("BytesIO 버퍼 생성 완료")

        try:
            # 구글 시트에서 기존 데이터 읽기
            logger.info(f"구글 시트 데이터 읽기 시작: {product_name}")
            worksheet = get_or_create_worksheet("1BwaHW3p1VO7H0bvClvwI_j5kduEAchce9u1Kdngljdw", product_name)
            existing_data = worksheet.get_all_records()
            existing_df = pd.DataFrame(existing_data)
            logger.info(f"구글 시트 데이터 읽기 완료: {len(existing_df)} rows")

            # 동일한 파일명의 데이터 제거
            if not existing_df.empty:
                existing_df = existing_df[existing_df["file_name"] != file_name]
                logger.info(f"기존 시트에서 {file_name} 파일 데이터 제거 완료")

            # OCR 처리
            logger.info("OCR 처리 시작")
            page_texts = get_ocr_text_from_pdf(file_buffer, s3_resource, s3_bucket)
            if not page_texts:
                logger.info(f"{file_name} 파일은 2페이지 이하라서 데이터가 없습니다.")
                if not existing_df.empty:
                    # 기존 데이터만 업데이트
                    update_worksheet_with_dataframe(worksheet, existing_df)
                    logger.info("기존 데이터만 시트에 업데이트 완료")
                    # 성공 메시지 전송
                    client.chat_postMessage(
                        channel=channel_id,
                        thread_ts=thread_ts,
                        text=f"*덴프스 심의필 파일 처리가 완료되었습니다.*\n\n*파일명:* {file_name}\n*상품명:* {product_name}\n\n2페이지 이하의 파일이므로 데이터는 추가되지 않았습니다.",
                    )
                return existing_df if not existing_df.empty else None

            # 새로운 데이터 처리
            logger.info(f"새로운 데이터 처리 시작: {len(page_texts)} pages")
            new_df = pd.DataFrame(page_texts)
            if not new_df.empty:
                new_df["file_name"] = file_name
                new_df["product_name"] = product_name
                new_df = new_df[
                    ["product_name", "file_name", "page_number", "section_number", "text", "page_image_s3_url"]
                ]

                # 기존 데이터와 새로운 데이터 합치기
                if not existing_df.empty:
                    result_df = pd.concat([existing_df, new_df], ignore_index=True)
                else:
                    result_df = new_df

                # 시트 업데이트
                update_worksheet_with_dataframe(worksheet, result_df)
                logger.info(f"총 {len(result_df)}개의 행으로 DataFrame 업데이트 완료")

                # 성공 메시지 전송
                client.chat_postMessage(
                    channel=channel_id,
                    thread_ts=thread_ts,
                    text=f"*덴프스 심의필 파일 처리가 완료되었습니다.*\n\n*파일명:* {file_name}\n*상품명:* {product_name}\n*추가된 데이터 수:* {len(new_df)}개",
                )
                return result_df

        finally:
            file_buffer.close()
            logger.info("BytesIO 버퍼 정리 완료")

        return existing_df if not existing_df.empty else None

    except Exception as e:
        logger.exception(f"파일 처리 중 오류 발생: {str(e)}")
        # 에러 메시지 전송
        client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text=f"*덴프스 심의필 파일 처리 중 오류가 발생했습니다.*\n\n*파일명:* {file_name}\n*상품명:* {product_name}\n\n오류 내용: {str(e)}",
        )
        raise ServerError(e)
