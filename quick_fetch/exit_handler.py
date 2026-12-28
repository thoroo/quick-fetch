from quick_fetch import logger
from os import _exit


def clean_exit():
    try:
        from __main__ import DRIVER
    except ImportError:
        DRIVER = None

    try:
        from __main__ import TEMP_DIR
    except ImportError:
        TEMP_DIR = None

    # --- Close driver ONLY if it owns the browser ---
    if DRIVER:
        try:
            caps = getattr(DRIVER, "capabilities", {})

            # Attached sessions contain debuggerAddress
            attached = (
                "goog:chromeOptions" in caps
                and "debuggerAddress" in caps["goog:chromeOptions"]
            )

            if attached:
                logger.debug("Attached Chrome detected — not closing browser.")
            else:
                DRIVER.quit()

        except Exception:
            pass

    if TEMP_DIR:
        try:
            TEMP_DIR.cleanup()
        except Exception:
            pass

    logger.info("QuickFetch has cleaned up after itself")
    _exit(0)