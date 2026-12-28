import time
import pyautogui
import pyperclip
import validators
import chime
import os

from colorama import Fore
from quick_fetch import logger
from quick_fetch.driver import find_chrome

def get_mapped_key(type):
    key_mapping = {
        'image': 'o',
        'link': 'e'
    }
    return key_mapping.get(type)

def is_valid_url(url):
    from __main__ import USE_SOUND
    if validators.url(url):        
        logger.info(f'Found the following URL: {Fore.BLUE}{url}{Fore.WHITE}')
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
    logger.info(f'Found the following URL: {Fore.BLUE}{url}{Fore.WHITE}')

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

    logger.debug(f"Opening URL in browser: {Fore.BLUE}{url}{Fore.WHITE}")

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

def append_url():
    """Append URL to output file if not already present."""
    from __main__ import OUTPUT_TARGET
    from quick_fetch import logger
    import pyperclip
    import os

    url = pyperclip.paste().strip()

    if not url:
        logger.debug("No URL found in clipboard. Nothing saved.")
        return

    # Create file if missing
    if not os.path.exists(OUTPUT_TARGET):
        open(OUTPUT_TARGET, "w", encoding="utf-8").close()

    # Read existing URLs
    with open(OUTPUT_TARGET, "r", encoding="utf-8") as f:
        existing = {line.strip() for line in f if line.strip()}

    # Skip duplicates
    if url in existing:
        logger.debug(f"URL already exists. Skipping: {url}")
        return

    # Append on new line
    with open(OUTPUT_TARGET, "a", encoding="utf-8") as f:
        if os.path.getsize(OUTPUT_TARGET) > 0:
            f.write("\n")
        f.write(url)

    logger.debug(f"URL appended to file: {url}")