import base64
import io
import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Literal

import aiohttp
import boto3
import httpx
import requests
from bs4 import BeautifulSoup
from PIL import Image
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from api.common.config.setting import get_slack_key


@dataclass
class ImageData:
    content: str
    mime_type: str


def get_image_content_from_slack_url(slack_url: str) -> ImageData:
    headers = {"Authorization": f"Bearer {get_slack_key()['SLACK_TOKEN']}"}
    response = requests.get(slack_url, headers=headers)
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    mime_type = content_type.split(";")[0].strip()

    if not mime_type.startswith("image/"):
        mime_type = f'image/{slack_url.split(".")[-1].lower()}'
    # image_data = ImageData(content=base64.b64encode(response.content).decode("utf-8"), mime_type=mime_type)
    return response.content, mime_type


def from_slack_image_url_to_s3_url(slack_url: str, s3_bucket: str, s3_key: str, public_read: bool = True) -> str:
    # image_data = get_image_content_from_slack_url(slack_url)
    image_content, mime_type = get_image_content_from_slack_url(slack_url)
    s3_resource = boto3.resource("s3")

    s3_resource.Object(s3_bucket, s3_key).put(Body=image_content, ContentType=mime_type)
    if public_read:
        s3_resource.ObjectAcl(s3_bucket, s3_key).put(ACL="public-read")
    s3_url = f"https://{s3_bucket}.s3.amazonaws.com/{s3_key}"
    return s3_url


def get_image_content_from_url(url: str) -> ImageData:
    headers = {"Authorization": f"Bearer {get_slack_key()['SLACK_TOKEN']}"} if "slack" in url else {}
    response = requests.get(url, headers=headers)
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    mime_type = content_type.split(";")[0].strip()

    if not mime_type.startswith("image/"):
        mime_type = f'image/{url.split(".")[-1].lower()}'
    image_data = ImageData(content=base64.b64encode(response.content).decode("utf-8"), mime_type=mime_type)
    return image_data


async def fetch_url_content(
    url: str, return_type: Literal["text", "binary"] = "text", timeout: int = 30
) -> str | bytes:
    """
    Fetch and parse content from a URL using Playwright.
    Falls back to screenshot + OCR if text extraction yields insufficient content (< 100 chars).
    """

    if "slack" in url:
        headers = {"Authorization": f"Bearer {get_slack_key()['SLACK_TOKEN']}"}
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.content if return_type == "binary" else response.text

    # For binary requests, just return full page screenshot
    if return_type == "binary":
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                )
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    locale="ko-KR",
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
                await page.wait_for_timeout(5000)
                content = await page.screenshot(full_page=True)
                await browser.close()
                return content
        except Exception as e:
            logging.error(f"Error taking screenshot: {str(e)}")
            raise

    # For text requests, try HTML parsing first, then OCR fallback
    try:
        async with async_playwright() as p:
            # Launch browser with options for server environments (Docker/ECS)
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",  # Required for Docker/ECS without root privileges
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",  # Overcome limited /dev/shm in Docker
                    "--disable-gpu",
                ],
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                locale="ko-KR",
            )
            page = await context.new_page()

            # Navigate to URL with timeout
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)

            # Wait for dynamic content to load (increase wait time for heavy JS sites)
            await page.wait_for_timeout(5000)

            # Wait for network to be idle after initial load
            try:
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                logging.warning(f"Network idle timeout for {url}, continuing anyway")

            if return_type == "binary":
                # Get screenshot as binary if needed
                content = await page.screenshot(full_page=True)
            else:
                # Get the full page content
                html_content = await page.content()

                soup = BeautifulSoup(html_content, "html.parser")

                # Remove script, style, and other non-content elements
                for element in soup(["script", "style", "noscript", "iframe", "header", "footer", "nav"]):
                    element.decompose()

                # Try to find main content area
                main_content = (
                    soup.find("main")
                    or soup.find("article")
                    or soup.find("div", {"role": "main"})
                    or soup.find("div", {"class": ["content", "main-content", "product-detail", "item-detail"]})
                    or soup.find("body")
                )

                if main_content:
                    text = main_content.get_text(separator="\n", strip=True)
                else:
                    text = soup.get_text(separator="\n", strip=True)

                # Clean up whitespace
                lines = [line.strip() for line in text.split("\n") if line.strip()]
                content = "\n".join(lines)

            await browser.close()

            # If extracted text is too short, fall back to screenshot + OCR
            if len(content) < 100:
                logging.warning(
                    f"Extracted text too short ({len(content)} chars), falling back to screenshot + OCR for: {url}"
                )
                return await fetch_url_with_screenshot_ocr(url, timeout)

            return content

    except PlaywrightTimeoutError:
        logging.error(f"Timeout while fetching URL: {url} (timeout: {timeout}s)")
        raise
    except Exception as e:
        logging.error(f"Error fetching URL {url}: {str(e)}")
        raise


async def fetch_url_with_screenshot_ocr(url: str, timeout: int = 30) -> str:
    """
    Fetch URL content using screenshot + OCR for JavaScript-heavy sites.
    Takes 4-5 viewport screenshots with scrolling to capture main content.

    Args:
        url: The URL to fetch
        timeout: Maximum time to wait for page load in seconds

    Returns:
        Extracted text from screenshots via OCR
    """
    from api.common.util.upstage_ocr import get_text_from_binary

    screenshot_files = []

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                locale="ko-KR",
                viewport={"width": 1280, "height": 1024},  # Set viewport size
            )
            page = await context.new_page()

            # Navigate to URL
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            await page.wait_for_timeout(5000)

            # Take 5 screenshots with scrolling
            all_ocr_text = []
            num_screenshots = 5
            viewport_height = 1024

            logging.info(f"Taking {num_screenshots} screenshots with scrolling for OCR")

            for i in range(num_screenshots):
                # Scroll to position
                scroll_position = i * viewport_height
                await page.evaluate(f"window.scrollTo(0, {scroll_position})")
                await page.wait_for_timeout(1000)  # Wait for scroll

                # Take screenshot
                screenshot_bytes = await page.screenshot()

                # Save to temporary file
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                temp_file.write(screenshot_bytes)
                temp_file.close()
                screenshot_files.append(temp_file.name)

                # Run OCR on screenshot
                try:
                    with open(temp_file.name, "rb") as f:
                        ocr_text = get_text_from_binary(f)
                    all_ocr_text.append(ocr_text)
                    logging.info(f"Screenshot {i + 1}/{num_screenshots} OCR completed, extracted {len(ocr_text)} chars")
                except Exception as e:
                    logging.warning(f"OCR failed for screenshot {i + 1}: {str(e)}")

            await browser.close()

            # Combine all OCR results
            combined_text = "\n\n".join(all_ocr_text)
            logging.info(f"Total OCR text extracted: {len(combined_text)} characters")

            return combined_text

    except Exception as e:
        logging.error(f"Error in screenshot OCR for {url}: {str(e)}")
        raise

    finally:
        # Clean up temporary screenshot files
        for file_path in screenshot_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logging.info(f"Deleted temporary screenshot: {file_path}")
            except Exception as e:
                logging.warning(f"Failed to delete screenshot {file_path}: {str(e)}")


async def send_request(method, url, body=None, headers={}):
    """Sends an asynchronous HTTP request.
    Args:
      method: The HTTP method to use.
      url: The URL to send the request to.
      body: Optional JSON body to send with the request.
      headers: Optional headers to include in the request.

    Returns:
      The JSON response data.
    """
    async with aiohttp.ClientSession() as session:
        async with session.request(method, url, json=body, headers=headers) as response:
            data = await response.json()
            return data


def get_contents_from_url(url, timeout=15):
    """
    Fetches and extracts the main textual content from a web page.

    Parameters:
      url (str): The URL of the web page to extract content from.

    Returns:
      str: The main textual content of the web page, or None if an error occurs.
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Referer": "https://google.com",
            "Cookie": "name=google;",
        }
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()  # Raises an HTTPError if the HTTP request returned an unsuccessful status code.
        response.encoding = response.apparent_encoding
        # Parse the content with BeautifulSoup
        soup = BeautifulSoup(response.text, "html.parser")

        # Attempt to find the main content by common tags or identifiers
        main_content = (
            soup.find("main") or soup.find("article") or soup.find("div", {"role": "main"}) or soup.find("body") or soup
        )

        # Return the text content of the main container, or the whole body if no container is found
        return " ".join(t for t in main_content.strings if t.parent.name not in ["script", "style"])
    except Exception as e:
        logging.error(f"An error occurred: {e}")
        return None


def download_file(url: str, filename):
    headers = {"Authorization": f"Bearer {get_slack_key()['SLACK_TOKEN']}"} if "slack" in url else {}
    r = requests.get(url, headers=headers)
    if r.status_code == 200:
        with open(filename, "wb") as f:
            f.write(r.content)
        return True
    else:
        return False
