import os
import time
import shutil
from enum import Enum, auto
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from threading import Lock
from urllib.parse import parse_qs, urlparse

import chime
import pyperclip
import requests

from quick_fetch import logger
from quick_fetch.driver import set_download_directory
from quick_fetch.file import file_exists, file_exists_in_stem_index, unzip_downloaded
from quick_fetch.xpath import is_xpath
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException


_browser_download_lock = Lock()


def download_wait(directory, timeout):
    """Return the single completed file in this action's staging directory."""
    deadline = time.monotonic() + timeout
    while True:
        files = [path for path in directory.iterdir() if path.is_file()]
        if files and not any(path.suffix.lower() == ".crdownload" for path in files):
            if len(files) != 1:
                raise OSError("Chrome saved multiple files for this action")
            return files[0]

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"Browser download timed out ({timeout} s)")
        time.sleep(min(0.25, remaining))


def _download_from_click(element):
    from __main__ import CONFIG, DRIVER, TEMP_DIR, USE_SOUND

    # Chrome's download setting applies to the browser context, so overlapping
    # QuickFetch hotkeys must wait until the current action has finished.
    with _browser_download_lock:
        try:
            timeout = CONFIG.read_download_timeout()
            directory = Path(mkdtemp(prefix="download-", dir=TEMP_DIR.name))
            set_download_directory(DRIVER, directory)
            try:
                element.click()
                return download_wait(directory, timeout)
            finally:
                try:
                    DRIVER.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "default"})
                except WebDriverException as exc:
                    logger.warning(f"Could not restore Chrome's download setting: {exc}")
        except (ValueError, OSError, WebDriverException) as exc:
            logger.error(f"Browser download failed: {exc}")
            if USE_SOUND:
                chime.error()
            return None


def _find_download_element(driver, xpath):
    try:
        return WebDriverWait(driver, timeout=10, poll_frequency=1).until(
            EC.element_to_be_clickable((By.XPATH, xpath))
        )
    except TimeoutException:
        logger.error(f"Element not found or not clickable for XPath: {xpath}")
    except WebDriverException as exc:
        logger.error(f"Could not find download element for XPath {xpath}: {exc}")
    return None


class ImageDownloadOutcome(Enum):
    SAVED = auto()
    ALREADY_PRESENT = auto()
    FAILED = auto()


def download_image(url):
    return download_image_outcome(url) is ImageDownloadOutcome.SAVED


def download_image_outcome(url, *, session=None):
    from __main__ import OUTPUT_TARGET, CHECK_AGAINST_STEMS

    if not url:
        logger.error("No image URL provided")
        return ImageDownloadOutcome.FAILED

    try:
        file_name = os.path.basename(urlparse(url).path)
    except ValueError as exc:
        logger.error(f"Invalid image URL: {exc}")
        return ImageDownloadOutcome.FAILED
    if not file_name:
        logger.error(f"Could not determine filename from URL: {url}")
        return ImageDownloadOutcome.FAILED

    file_path = os.path.join(OUTPUT_TARGET, file_name)

    if file_exists(file_path):
        if not os.path.isfile(file_path):
            logger.error(f"Image destination is not a file: {file_path}")
            return ImageDownloadOutcome.FAILED
        logger.debug(f"Skipping because file exists in output: {file_path}")
        return ImageDownloadOutcome.ALREADY_PRESENT

    if CHECK_AGAINST_STEMS and file_exists_in_stem_index(file_path, CHECK_AGAINST_STEMS):
        logger.debug(f"Skipping because stem exists in check dir: {file_path}")
        return ImageDownloadOutcome.ALREADY_PRESENT

    try:
        get = requests.get if session is None else session.get
        if session is not None:
            # Keep each image request independent while reusing connections.
            session.cookies.clear()
        out_file = NamedTemporaryFile(
            dir=os.path.dirname(file_path) or ".", prefix=".quick-fetch-", suffix=".part",
            delete=False,
        )
        try:
            with out_file, get(url, stream=True, timeout=20) as response:
                response.raise_for_status()
                shutil.copyfileobj(response.raw, out_file)

            try:
                # Windows rename and POSIX hard linking both fail if the name is taken.
                if os.name == "nt":
                    os.rename(out_file.name, file_path)
                else:
                    os.link(out_file.name, file_path)
            except FileExistsError:
                if not os.path.isfile(file_path):
                    raise
                logger.debug(f"Skipping because file exists in output: {file_path}")
                return ImageDownloadOutcome.ALREADY_PRESENT
        finally:
            Path(out_file.name).unlink(missing_ok=True)

        logger.debug(f"Saved image to: {file_path}")
        return ImageDownloadOutcome.SAVED
    except Exception as e:
        logger.error(f"Failed to download image: {e}")
        return ImageDownloadOutcome.FAILED


def download_file(xpath):
    from __main__ import OUTPUT_TARGET, DRIVER, CHECK_AGAINST_STEMS

    logger.debug('Attempting to download the file...')

    element = _find_download_element(DRIVER, xpath)
    if element is None:
        return None

    try:
        url = element.get_attribute('href')
    except WebDriverException as exc:
        logger.error(f"Error getting URL attribute: {exc}")
        return None

    if not url:
        logger.error("Clickable element has no href attribute")
        return None

    parsed_url = urlparse(url)
    query_dict = parse_qs(parsed_url.query)

    if 'download' in query_dict and query_dict['download']:
        name = query_dict['download'][0]
    else:
        name = os.path.basename(parsed_url.path)

    if not name:
        logger.error(f"Could not determine filename from URL: {url}")
        return None

    logger.debug(f'Found the following filename from URL: {name}')
    output_path = os.path.join(OUTPUT_TARGET, name)

    if file_exists(output_path):
        logger.debug(f"File already exists: {output_path}")
        return None

    if CHECK_AGAINST_STEMS and file_exists_in_stem_index(output_path, CHECK_AGAINST_STEMS):
        logger.debug("File already exists in check directory")
        return None

    logger.debug(f"Clicking element to trigger download: {xpath}")
    return _download_from_click(element)


def download(download_type):
    from __main__ import DRIVER, OUTPUT_TARGET, USE_SOUND

    logger.debug(f"Download requested with: {download_type!r}")

    # ------------------------------------------------------------
    # Clipboard image URL
    # ------------------------------------------------------------
    if download_type == 'image':
        url = pyperclip.paste()
        if not download_image(url):
            return

    # ------------------------------------------------------------
    # Config dictionary
    # ------------------------------------------------------------
    elif isinstance(download_type, dict):
        logger.debug('Download has sub instructions..')
        method = download_type.get('method')
        xpath = download_type.get('xpath')
        attr = download_type.get('attr', 'src')
        transform = download_type.get('transform')
        rename_file = download_type.get('rename_file')

        if rename_file:
            for key, value in rename_file.items():
                if key.startswith('add_prefix'):
                    logger.warning('"add_prefix" is not implemented yet')
                elif key.startswith('add_suffix'):
                    logger.warning('"add_suffix" is not implemented yet')

        if not method or not xpath:
            logger.error("Missing required keys: method and/or xpath")
            return

        # --------------------------------------------------------
        # Download image from page element
        # --------------------------------------------------------
        if method == 'image' and attr:
            logger.debug(f"Using XPath: {xpath}")
            logger.debug(f"Current URL: {DRIVER.current_url}")

            wait = WebDriverWait(DRIVER, 15)
            try:
                elements = wait.until(
                    EC.presence_of_all_elements_located((By.XPATH, xpath))
                )
            except TimeoutException:
                logger.error("No elements found for XPath after waiting")
                return

            logger.debug(f"Found {len(elements)} matching element(s)")
            downloaded_any = False

            for element in elements:
                try:
                    url = element.get_attribute(attr)
                    if not url:
                        continue

                    if transform and isinstance(transform, dict):
                        replace_rules = transform.get('replace', [])
                        for old, new in replace_rules:
                            url = url.replace(old, new)

                    logger.debug(f'Found URL for download: {url}')

                    if download_image(url):
                        downloaded_any = True
                        break

                except Exception as e:
                    logger.error(f"Failed to process element: {e}")

            if not downloaded_any:
                logger.warning("No images were downloaded successfully")
                return

        # --------------------------------------------------------
        # Click to download and unzip
        # --------------------------------------------------------
        elif method == 'unzip':
            element = _find_download_element(DRIVER, xpath)
            if element is None:
                return
            archive = _download_from_click(element)
            if archive is None:
                return
            try:
                unzip_downloaded(archive, OUTPUT_TARGET)
            except Exception as exc:
                logger.error(f"Could not extract downloaded ZIP {archive.name}: {exc}")
                if USE_SOUND:
                    chime.error()
                return
            finally:
                # The browser download created this directory for this action.
                try:
                    shutil.rmtree(archive.parent)
                except OSError as exc:
                    logger.warning(f"Could not clean up browser download {archive.name}: {exc}")

        else:
            logger.error(f"Unsupported method: {method}")
            return

    # ------------------------------------------------------------
    # Direct XPath file download
    # ------------------------------------------------------------
    elif is_xpath(download_type):
        logger.debug(f'Download has an XPath: {download_type}')

        file_path = download_file(xpath=download_type)
        if file_path is None:
            return

        try:
            shutil.move(src=file_path, dst=OUTPUT_TARGET)
        except OSError as exc:
            logger.error(f"Could not move downloaded file {file_path.name}: {exc}")
            if USE_SOUND:
                chime.error()
            return

    else:
        logger.error(f"Unsupported download type: {download_type!r}")
        return

    logger.info('File was successfully downloaded!')
    if USE_SOUND:
        chime.success()
