from quick_fetch import logger


def clean_exit(driver, temp_dir):
    """Release resources while letting the caller set the process exit status."""
    if driver is not None:
        try:
            if getattr(driver, "_quickfetch_attached", False):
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
