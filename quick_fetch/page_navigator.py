from urllib.parse import urlparse

import chime
import pyautogui
import pyperclip
from colorama import Fore
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from quick_fetch import logger
from quick_fetch.url_handler import get_url_from_mouse, get_url_from_window


def click_navigator(image):
    """Click a visible pagination link when it points to the current hostname."""
    from __main__ import USE_SOUND

    try:
        button = pyautogui.locateCenterOnScreen(str(image))
    except pyautogui.ImageNotFoundException:
        button = None
    if button is None:
        logger.error("Could not locate pagination button: %s", image)
        return

    # Clear stale clipboard contents before asking Chrome to copy each URL.
    pyperclip.copy("")
    current_url = get_url_from_window()
    if not current_url:
        return
    pyautogui.moveTo(button)
    pyperclip.copy("")
    button_url = get_url_from_mouse("link")
    if not button_url:
        return

    current_host = urlparse(current_url).hostname
    button_host = urlparse(button_url).hostname
    if not current_host or current_host != button_host:
        logger.error("Hostname mismatch for current window and pagination link.")
        if USE_SOUND:
            chime.error()
        return

    pyautogui.click(button)


def click_on_page(xpath):
    from __main__ import DRIVER
    try:
        logger.debug(f'Clicking on the following element: {Fore.BLUE}{xpath}{Fore.WHITE}')
        WebDriverWait(DRIVER, timeout=10, poll_frequency=2).until(EC.element_to_be_clickable((By.XPATH, xpath))).click()
    except Exception as e:
        logger.error(f'An error occurred while clicking on the element: {e}')
