import os
import time
from pathlib import Path
from threading import Lock

import pyautogui
import pyperclip
import validators
import chime

from quick_fetch import logger
from quick_fetch.driver import find_chrome

_url_indexes = {}
_url_index_lock = Lock()

def get_mapped_key(type):
    key_mapping = {
        'image': 'o',
        'link': 'e'
    }
    return key_mapping.get(type)

def is_valid_url(url):
    from __main__ import USE_SOUND
    if validators.url(url):        
        logger.debug("Found the following URL: %s", url)
        return True
    else:
        logger.error(f'Could not find a valid URL!')
        if USE_SOUND:
            chime.warning()
        return False

def get_url_from_mouse(type):
    """Grab URL from underneath mouse pointer"""
    key = get_mapped_key(type)

    pyautogui.rightClick()
    pyautogui.press(key)
    url = pyperclip.paste()

    if is_valid_url(url):
        return url

    return None

def get_url_from_window():
    pyautogui.hotkey('altleft', 'd')
    time.sleep(0.2)
    pyautogui.hotkey('ctrl', 'c')
    url = pyperclip.paste()

    if is_valid_url(url):
        logger.debug('URL is valid')
        return url

    return None

def get_url_from_chrome_window():
    current_chrome = find_chrome()
    url = 'https://' + current_chrome.child_window(title='Address and search bar', control_type='Edit').get_value()
    if is_valid_url(url):
        return url

    return None

def move_to_url():
    from __main__ import DRIVER
    from selenium.common.exceptions import InvalidSessionIdException

    url = pyperclip.paste().strip()
    if not url:
        logger.error("No URL found in clipboard.")
        return False

    logger.debug(f"Opening URL in browser: {url}")

    try:
        # Make sure the browser session is still alive
        _ = DRIVER.window_handles

        DRIVER.get(url)
        return True

    except InvalidSessionIdException:
        logger.error("Selenium session is invalid. Browser may have closed.")
        return False
    except Exception as e:
        logger.error(f"Failed to open URL in browser: {e}")
        return False

def save_url():
    from __main__ import OUTPUT_TARGET
    url = pyperclip.paste()
    with open(OUTPUT_TARGET, 'a') as file:
        file.write(url + '\n')

def close_tab():
    pyautogui.hotkey('ctrl', 'w')


def _file_signature(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def append_url():
    """Append URL to output file if not already present."""
    from __main__ import OUTPUT_TARGET

    url = pyperclip.paste().strip()

    if not url:
        logger.debug("No URL found in clipboard. Nothing saved.")
        return

    path = Path(OUTPUT_TARGET).resolve()
    with _url_index_lock:
        with path.open("a+", encoding="utf-8") as file:
            before = path.stat()
            signature = _file_signature(before)
            cached_signature, existing = _url_indexes.get(path, (None, None))
            # Refresh on the next action after an edit, truncation, or replacement
            # changes the file's identity, size, or timestamps.
            if signature != cached_signature:
                file.seek(0)
                existing = {line for raw in file if (line := raw.strip())}
                _url_indexes[path] = signature, existing

            if url in existing:
                logger.debug(f"URL already exists. Skipping: {url}")
                return

            # Invalidate before writing so a failed write is re-read next time.
            del _url_indexes[path]
            text = ("\n" if before.st_size else "") + url
            file.write(text)

        # Windows can update the modification time when the writer closes.
        try:
            after = path.stat()
        except FileNotFoundError:
            return
        expected_size = before.st_size + len(text.replace("\n", os.linesep).encode("utf-8"))
        if (after.st_dev == before.st_dev and after.st_ino == before.st_ino
                and after.st_size == expected_size and "\n" not in url and "\r" not in url):
            existing.add(url)
            _url_indexes[path] = _file_signature(after), existing

    logger.debug(f"URL appended to file: {url}")
