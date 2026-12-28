import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from pywinauto import Application

from quick_fetch import logger
from selenium.webdriver.common.by import By

from selenium.common.exceptions import NoSuchElementException

def find_chrome():
    """Finds the top most Chrome application that is currently open"""
    logger.debug('Attempting to find current Chrome window')
    app = Application(backend='uia')
    app = app.connect(title_re='.*Chrome.*', class_name='Chrome_WidgetWin_1', visible_only=True, found_index=0)
    logger.debug('Found top most Chrome window!')
    return app.top_window()

def element_exist(xpath):
    """Checks whether a certain element using XPath exists on the page or note."""
    from __main__ import DRIVER

    try:
        time.sleep(0.5)
        DRIVER.find_element(By.XPATH, xpath)
    except NoSuchElementException:
        return False
    return True

def create_driver(dir: str, headless: bool):
    """Attach to existing Chrome (debug mode) or launch new instance"""

    # ---------- ATTACH ----------
    try:
        attach_options = Options()
        attach_options.add_experimental_option(
            "debuggerAddress", "127.0.0.1:9222"
        )

        logger.debug("Attempting to attach to existing Chrome session...")
        driver = webdriver.Chrome(options=attach_options)
        logger.debug("Attached to existing Chrome session!")
        return driver

    except Exception as e:
        logger.debug(f"Attach failed: {e}")
        logger.debug("Launching new Chrome instance...")

    # ---------- NEW INSTANCE ----------
    options = Options()

    if headless:
        options.add_argument("--headless=new")

    options.add_argument("--log-level=3")

    if dir:
        options.add_experimental_option("prefs", {
            "download.default_directory": dir,
            "download.prompt_for_download": False
        })

    return webdriver.Chrome(options=options)
    """
    Creates a Chrome driver that grabs or fetches files/images in the background
    
    Args:
        dir (str): Directory to use as download location
    """
    options = Options()

    if headless:
        logger.debug("Headless ignored when attaching to existing Chrome")

    options.add_argument(f'--log-level=3')
    options.add_argument('--ignore-certificate-errors')
    options.add_argument('--user-agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36"')
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.set_capability('browserVersion', '117')

    if dir:
        options.add_experimental_option('prefs', {
            'profile.default_content_settings.popups': 0,
            'download.default_directory': r'%s' %dir,
            'download.prompt_for_download': False,
            'download.directory_upgrade': True
            })
    
    logger.debug('Successfully created a Chrome driver!')
    
    try:
        options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
        logger.debug("Attempting to attach to existing Chrome session...")
        driver = webdriver.Chrome(options=options)
        logger.debug("Attached to existing Chrome session!")
        return driver
    except Exception:
        logger.debug("No debug Chrome found, launching new instance...")
        return webdriver.Chrome(options=options)