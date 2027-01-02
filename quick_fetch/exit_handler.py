from subprocess import TimeoutExpired

from quick_fetch import logger


def _disconnect_attached_driver(driver):
    service = driver.service
    process = service.process
    if process is None:
        return
    # Skip Selenium's implicit service shutdown at interpreter exit.
    service.process = None
    try:
        if process.poll() is None:
            # Stop the ChromeDriver child directly. Selenium's service shutdown
            # calls an HTTP endpoint that can wait for an unresponsive session.
            process.terminate()
        try:
            process.wait(timeout=2)
        except TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
        if process.stdin is not None:
            process.stdin.close()
    finally:
        driver.command_executor.close()


def clean_exit(driver, temp_dir):
    """Release resources while letting the caller set the process exit status."""
    if driver is not None:
        try:
            if getattr(driver, "_quickfetch_attached", False):
                _disconnect_attached_driver(driver)
                logger.debug("Attached Chrome detected. Leaving the browser open.")
            else:
                driver.quit()
        except Exception as exc:
            logger.warning(f"Could not close the Chrome driver: {exc}")

    if temp_dir is not None:
        try:
            temp_dir.cleanup()
        except OSError as exc:
            logger.warning(f"Could not remove the temporary download directory: {exc}")
