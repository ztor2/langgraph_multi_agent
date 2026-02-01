import io
from abc import ABC, abstractmethod
from typing import List, Optional

import pandas as pd

from api.common.config.constant import SLACK_FORMAT_INSTRUCTION
from api.common.util.logger import log_core, log_execution_time, setup_logger
from api.common.util.spreadsheet import get_worksheet
from api.common.util.upstage_ocr import get_text_from_binary
from api.common.util.url import fetch_url_content
from api.core.prompt.samsungfire_guide import example_prompt, guidelines_prompt
from api.core.provider.chat import chat_completion

logger = setup_logger(name=__name__)


class BaseCopyReviewer(ABC):
    """Base class for all copy reviewers."""

    @abstractmethod
    async def review_copy(self, text: str, files: Optional[List[dict]] = None) -> str:
        """Review the copy text and return feedback.

        Args:
            text: The copy text to review
            files: Optional list of file attachments with metadata

        Returns:
            str: Review feedback
        """
        pass

    @abstractmethod
    def get_guidelines(self) -> str:
        """Get the review guidelines for this reviewer."""
        pass

    @abstractmethod
    def get_examples(self) -> str:
        """Get example reviews for this reviewer."""
        pass


class BaseSamsungfireReviewer(BaseCopyReviewer):
    """Reviewer for Samsung Fire copy."""

    GSPREAD_KEY = "1W4KEUZHFYIqDum7FQqf_BUBs3Ru8lLqPd4DkVHu0RDU"
    WORKSHEET_NAME = "심의유의표현_누적(A1)"

    @log_execution_time(logger, "Get Spreadsheet Data")
    def get_gspread_data(self) -> str:
        worksheet = get_worksheet(spreadsheet_key=self.GSPREAD_KEY, worksheet_name=self.WORKSHEET_NAME)
        all_data = worksheet.get_values(
            "B6:Z"
        )  # Using 'Z' ensures we get all columns, gspread will automatically stop at the last used column
        df = pd.DataFrame(columns=all_data[0], data=all_data[1:])
        logger.info(f"Successfully fetched {len(all_data)} rows from spreadsheet")
        return df.to_json(orient="records")

    def get_guidelines(self) -> str:
        return guidelines_prompt

    def get_examples(self) -> str:
        return example_prompt

    @log_core("adcopy_review")
    async def review_copy(self, text: str, files: Optional[List[dict]] = None) -> str:
        """Review Samsung Fire copy text and attached files."""
        try:
            logger.info("Starting copy validation process")
            logger.debug(f"Input text length: {len(text)}")

            # Extract just the ad copy from the text
            clean_text_response = await chat_completion(
                user_message=f"요청사항에서 삼성화재 광고 문구만 뽑아줘\n 요청사항: '''{text}''' 답변에는 오직 삼성화재 광고문구만 있어야 돼",
                add_instruction=SLACK_FORMAT_INSTRUCTION,
            )
            clean_text = clean_text_response.content
            logger.debug(f"Extracted clean text length: {len(clean_text)}")

            # Process any attached files
            file_text = await self._process_files(files) if files else ""
            if file_text:
                clean_text = f"{clean_text}\n{file_text}"
                logger.debug("Added file content to clean text")

            # Format the validation prompt
            validation_prompt = self._format_validation_prompt(clean_text)

            # Get validation feedback
            logger.info("Calling Gemini for validation")
            result = await chat_completion(
                user_message=validation_prompt, provider="google", model="gemini-2.0-flash-lite-001"
            )

            return result.content

        except Exception as e:
            logger.exception(f"Error validating Samsung Fire copy: {str(e)}")
            raise

    @log_core("adcopy_review")
    async def _process_files(self, files: List[dict]) -> str:
        """Process attached files and extract text content."""
        available_image_types = ["png", "jpg", "jpeg", "bmp", "tiff", "heic"]
        available_doc_types = ["pptx", "xlsx", "pdf"]
        text_file_types = ["txt", "doc", "docx", "csv"]

        file_texts = []
        logger.info(f"Processing {len(files)} files")

        for file in files:
            file_name = file.get("name", "")
            file_type = file_name.split(".")[-1].lower()
            logger.debug(f"Processing file: {file_name} (type: {file_type})")

            if file_type in ["pptx", "pdf", "ppt", "xlsx"]:
                url = file.get("converted_pdf")
            else:
                url = file.get("url_private")

            if not url or not file_name:
                logger.warning(f"Missing file URL or name for file: {file_name}")
                continue

            try:
                file_content = await fetch_url_content(url, "binary")
                if not isinstance(file_content, bytes):
                    logger.error(f"Expected bytes from fetch_url_content for {file_name}, got {type(file_content)}")
                    continue

                file_buffer = io.BytesIO(file_content)
                logger.debug(f"Successfully fetched content for {file_name}")

                if file_type in available_image_types:
                    text = get_text_from_binary(file_buffer)
                    logger.debug(f"Extracted text from image: {file_name}")
                    file_texts.append(f"아래는 이미지 콘텐츠 입니다.\n{text}")

                elif file_type in text_file_types:
                    # For text-based files, decode directly
                    text = file_content.decode("utf-8", errors="ignore")
                    logger.debug(f"Decoded text file: {file_name}")
                    file_texts.append(f"아래는 파일 콘텐츠 입니다.\n{text}")

                elif file_type in available_doc_types:
                    text = get_text_from_binary(file_buffer)
                    logger.debug(f"Extracted text from document: {file_name}")
                    file_texts.append(f"아래는 파일 콘텐츠 입니다.\n{text}")

                else:
                    logger.warning(f"Unsupported file type: {file_type} for file {file_name}")
                    file_texts.append(
                        f"첨부한 파일이 분석할 수 없는 형식입니다. 분석할 수 있는 파일 형식은 {', '.join(available_image_types + available_doc_types + text_file_types)} 입니다."
                    )

            except Exception as e:
                logger.exception(f"Error processing file {file_name}: {str(e)}")
                raise Exception(f"파일 처리 중 오류가 발생했습니다: {str(e)}")

        logger.info(f"Successfully processed {len(file_texts)} files")
        return "\n\n".join(file_texts)

    def _format_validation_prompt(self, text: str) -> str:
        """Format the validation prompt with guidelines and examples."""
        return f"""

적용 예시:
{self.get_examples()}

광고 심의 가이드라인:
{self.get_guidelines()}

심의 가이드라인 데이터:
{self.get_gspread_data()}


광고 문구:
'''{text}'''

---------------------------------------

위에 triple backticks 안에 있는 문장은 삼성화재 광고 문구들입니다. 

각 광고 문구들에 대해서 다음 단계를 각각 진행하고 답변해줘

1단계: 광고 문구가 심의 가이드라인에 부합하는지 확인해주세요. 부합하면 "적합"이라고 출력하고, 2단계와 3단계는 진행하지 않습니다.

2단계: 광고 문구가 심의 가이드라인에 부합하지 않으면, 어떤 부분이 부적합한지 이유를 설명해주세요.

3단계: 심의가이드라인 데이터에서 유사 사례가 있으면 <유사 사례(년월/보종/◎ 심의 시 오류표현 및 주의 사항)>와 <불가사유 및 대체방안>을 알려줘

4단계: 광고 문구를 심의 가이드라인에 맞게 수정해주세요.
"""
