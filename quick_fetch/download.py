import os
import time
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import chime
import pyperclip
import requests
from colorama import Fore

from quick_fetch import logger
from quick_fetch import constants as const
from quick_fetch.file import file_exists, file_exists_in_stem_index, unzip_downloaded
from quick_fetch.page_navigator import click_on_page
from quick_fetch.exit_handler import clean_exit
from quick_fetch.xpath import is_xpath
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException


def download_wait(dir_path, nfiles=None):
    """
    Wait for downloads to finish with a timeout.
    """
    from __main__ import USE_SOUND, CONFIG

    timeout = CONFIG.read_general(const.KEY_DOWNLOAD_TIMEOUT)
    seconds = 0
    waiting = True
    messaged = False
    files = []

    while waiting and seconds < timeout:
        time.sleep(1)
        seconds += 1
        files = os.listdir(dir_path)

        if nfiles is not None and len(files) != nfiles:
            waiting = True
        else:
            waiting = False

        for filename in files:
            if filename.endswith('.crdownload'):
                waiting = True
                break

        if not messaged and len(files) > 0:
            logger.info(f'{Fore.WHITE}{Fore.BLUE}Download has started!{Fore.WHITE}')
            messaged = True

    if seconds >= timeout and waiting:
        logger.error(f'Checking for downloaded file timed out after {timeout} seconds..')
        if USE_SOUND:
            chime.error()
        clean_exit()

    if len(files) == 0:
        return False

    logger.debug(f'{Fore.GREEN}Received downloaded file!{Fore.WHITE}')
    return True


def download_image(url):
    from __main__ import OUTPUT_TARGET, CHECK_AGAINST_STEMS

    if not url:
        logger.error("No image URL provided")
        return False

    file_name = os.path.basename(urlparse(url).path)
    if not file_name:
        logger.error(f"Could not determine filename from URL: {url}")
        return False

    file_path = os.path.join(OUTPUT_TARGET, file_name)

    if file_exists(file_path):
        logger.debug(f"Skipping because file exists in output: {file_path}")
        return False

    if CHECK_AGAINST_STEMS and file_exists_in_stem_index(file_path, CHECK_AGAINST_STEMS):
        logger.debug(f"Skipping because stem exists in check dir: {file_path}")
        return False

    try:
        with requests.get(url, stream=True, timeout=20) as response:
            response.raise_for_status()
            with open(file_path, 'wb') as out_file:
                shutil.copyfileobj(response.raw, out_file)
        logger.debug(f"Saved image to: {file_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to download image: {e}")
        return False


def download_file(xpath):
    from __main__ import TEMP_DIR, OUTPUT_TARGET, DRIVER, CHECK_AGAINST_STEMS

    logger.debug('Attempting to download the file...')

    try:
        element = WebDriverWait(DRIVER, timeout=10, poll_frequency=1).until(
            EC.element_to_be_clickable((By.XPATH, xpath))
        )
        url = element.get_attribute('href')
    except TimeoutException:
        logger.error(f'Element not found or not clickable for XPath: {xpath}')
        return False
    except Exception as e:
        logger.error(f'Error getting URL attribute: {e}')
        return False

    if not url:
        logger.error("Clickable element has no href attribute")
        return False

    parsed_url = urlparse(url)
    query_dict = parse_qs(parsed_url.query)

    if 'download' in query_dict and query_dict['download']:
        name = query_dict['download'][0]
    else:
        name = os.path.basename(parsed_url.path)

    if not name:
        logger.error(f"Could not determine filename from URL: {url}")
        return False

    logger.debug(f'Found the following filename from URL: {name}')
    output_path = os.path.join(OUTPUT_TARGET, name)

    if file_exists(output_path):
        logger.debug(f"File already exists: {output_path}")
        return False

    if CHECK_AGAINST_STEMS and file_exists_in_stem_index(output_path, CHECK_AGAINST_STEMS):
        logger.debug("File already exists in check directory")
        return False

    logger.debug(f"Clicking element to trigger download: {xpath}")
    click_on_page(xpath)

    logger.debug("Waiting for browser download to appear in temp dir...")
    if not download_wait(TEMP_DIR.name):
        return False

    return True


def download(download_type):
    from __main__ import DRIVER, TEMP_DIR, USE_SOUND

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

                    logger.debug(f'Found URL for download: {Fore.BLUE}{url}{Fore.WHITE}')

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
            click_on_page(xpath)
            if not download_wait(TEMP_DIR.name):
                return
            unzip_downloaded()

        else:
            logger.error(f"Unsupported method: {method}")
            return

    # ------------------------------------------------------------
    # Direct XPath file download
    # ------------------------------------------------------------
    elif is_xpath(download_type):
        logger.debug(f'Download has an XPath: {download_type}')

        if download_file(xpath=download_type):
            temp_files = os.listdir(TEMP_DIR.name)
            if not temp_files:
                logger.error("Download succeeded but temp directory is empty")
                return

            file_path = Path(TEMP_DIR.name, temp_files[0])
            shutil.move(src=file_path, dst=OUTPUT_TARGET)
        else:
            return

    else:
        logger.error(f"Unsupported download type: {download_type!r}")
        return

    logger.info(f'{Fore.GREEN}File was successfully downloaded!{Fore.WHITE}')
    if USE_SOUND:
        chime.success()