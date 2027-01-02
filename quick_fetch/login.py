
from quick_fetch.driver import create_driver
from quick_fetch import logger

from selenium.common.exceptions import WebDriverException

def is_browser_closed(driver):
    try:
        driver.title
        return False
    except (WebDriverException, AttributeError):
        return True

def login_driver(url):
    logger.info("Login authentication is required in the open Chrome driver browser")
    LOGIN_DRIVER = create_driver(dir="", headless=False)

    LOGIN_DRIVER.get(url)

    # TODO Check when user has authenticated and copy the cookies into the resource folder for the main driver
