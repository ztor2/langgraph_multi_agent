"""
Playwright-based web scraping utilities for ad copy generation.
Optimized for e-commerce sites with heavy JavaScript.
"""

import logging
import os
import tempfile

from playwright.async_api import async_playwright

from api.common.util.upstage_ocr import get_text_from_binary

logger = logging.getLogger(__name__)


async def fetch_url_for_adcopy(url: str, timeout: int = 30) -> str:
    """Fetch URL content optimized for ad copy generation."""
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
                    "--disable-blink-features=AutomationControlled",  # Hide automation
                ],
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                locale="ko-KR",
                viewport={"width": 1280, "height": 1024},
                extra_http_headers={
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
                    "Accept-Encoding": "gzip, deflate, br",
                    "Connection": "keep-alive",
                    "Upgrade-Insecure-Requests": "1",
                    "Cache-Control": "max-age=0",
                },
                ignore_https_errors=True,
            )
            page = await context.new_page()

            # Remove webdriver property to avoid bot detection
            await page.add_init_script(
                """
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """
            )

            logger.info(f"Loading page: {url}")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
                logger.info(f"Page loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load page: {type(e).__name__} - {str(e)}")
                raise

            await page.wait_for_timeout(5000)
            logger.info(f"Waited 5 seconds for JavaScript execution")

            # Take 4 screenshots with scrolling to capture main product content
            all_ocr_text = []
            num_screenshots = 4
            viewport_height = 1024

            logger.info(f"Capturing {num_screenshots} screenshots with scrolling")

            for i in range(num_screenshots):
                # Scroll to position
                scroll_position = i * viewport_height
                await page.evaluate(f"window.scrollTo(0, {scroll_position})")
                await page.wait_for_timeout(1000)

                # Take screenshot
                try:
                    screenshot_bytes = await page.screenshot()
                    logger.info(f"Screenshot {i + 1}/{num_screenshots} captured ({len(screenshot_bytes)} bytes)")
                except Exception as e:
                    logger.error(f"Failed to capture screenshot {i + 1}: {str(e)}")
                    continue

                # Save to temporary file
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                temp_file.write(screenshot_bytes)
                temp_file.close()
                screenshot_files.append(temp_file.name)
                logger.info(f"Saved screenshot to: {temp_file.name}")

                # Run OCR on screenshot
                try:
                    with open(temp_file.name, "rb") as f:
                        ocr_text = get_text_from_binary(f)
                    all_ocr_text.append(ocr_text)
                    logger.info(f"Screenshot {i + 1}/{num_screenshots} OCR completed ({len(ocr_text)} chars)")
                except Exception as e:
                    logger.error(f"OCR failed for screenshot {i + 1}: {str(e)}")

            await browser.close()

            # Combine all OCR results
            combined_text = "\n\n".join(all_ocr_text)
            logger.info(f"Total OCR text extracted: {len(combined_text)} characters")

            return combined_text

    except Exception as e:
        logger.error(f"Error in screenshot OCR for {url}: {str(e)}")
        raise

    finally:
        # Clean up temporary screenshot files
        for file_path in screenshot_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    logger.info(f"Deleted temp screenshot: {file_path}")
            except Exception as e:
                logger.warning(f"Failed to delete screenshot {file_path}: {str(e)}")
