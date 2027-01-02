import os
import time
from pathlib import Path
from urllib.request import urlopen

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from pywinauto import Application

from quick_fetch import logger

def find_chrome():
    """Finds the top most Chrome application that is currently open"""
    logger.debug('Attempting to find current Chrome window')
    app = Application(backend='uia')
    app = app.connect(title_re='.*Chrome.*', class_name='Chrome_WidgetWin_1', visible_only=True, found_index=0)
    logger.debug('Found top most Chrome window!')
    return app.top_window()

def element_exist(xpath):
    """Wait briefly for an optional XPath gate to appear."""
    from __main__ import DRIVER

    deadline = time.monotonic() + 0.5
    while True:
        try:
            DRIVER.find_element(By.XPATH, xpath)
        except NoSuchElementException:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(0.1, remaining))
        else:
            return True

def set_download_directory(driver, directory):
    """Route Chrome downloads to an absolute directory without a save prompt."""
    driver.execute_cdp_cmd("Browser.setDownloadBehavior", {
        "behavior": "allow",
        "downloadPath": str(Path(directory).resolve()),
    })


def start_debug_chrome():
    """Start the Windows launcher's Chrome session after startup validation."""
    def is_ready():
        try:
            with urlopen("http://127.0.0.1:9222/json", timeout=0.25):
                return True
        except OSError:
            return False

    if is_ready():
        return
    profile = Path(os.environ["TEMP"]) / "QuickFetchChrome"
    try:
        os.startfile(
            "chrome.exe", arguments=f'--remote-debugging-port=9222 --user-data-dir="{profile}"'
        )
    except OSError as exc:
        logger.debug(f"Could not open Chrome through the Windows launcher: {exc}")
        return

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not is_ready():
        time.sleep(0.1)


def create_driver(dir: str, headless: bool):
    """Attach to existing Chrome or launch a managed instance."""
    attach_options = Options()
    attach_options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")

    try:
        logger.debug("Attempting to attach to existing Chrome session...")
        driver = webdriver.Chrome(options=attach_options)
    except Exception as exc:
        logger.debug(f"Attach failed: {exc}")
    else:
        driver._quickfetch_attached = True
        logger.debug("Attached to existing Chrome session!")
        return driver

    logger.debug("Launching new Chrome instance...")
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--log-level=3")
    if dir:
        options.add_experimental_option("prefs", {
            "download.default_directory": dir,
            "download.prompt_for_download": False,
        })

    return webdriver.Chrome(options=options)
