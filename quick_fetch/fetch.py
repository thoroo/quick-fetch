from quick_fetch import logger
from quick_fetch.download import download
from quick_fetch.driver import element_exist
from quick_fetch.page_navigator import click_on_page
from quick_fetch.url_handler import append_url, close_tab, get_url_from_mouse, get_url_from_window, move_to_url


def run_actions(actions):
    """Run a manual action block in order. Return False if navigation aborts it."""
    from __main__ import DRIVER

    for key, value in actions.items():
        if key.startswith('click'):
            click_on_page(value)
        elif key.startswith('url_from_mouse'):
            get_url_from_mouse(value)
        elif key.startswith('url_from_window'):
            get_url_from_window()
        elif key.startswith('move_to_url'):
            if not move_to_url():
                logger.error("Failed to move to URL, aborting fetch.")
                return False
        elif key.startswith('gatekeeper'):
            if element_exist(value):
                click_on_page(value)
        elif key.startswith('download'):
            download(value)

            # Return to the original tab if a download opened a temporary one.
            original = getattr(DRIVER, "_quickfetch_original_tab", None)

            if original and DRIVER.current_window_handle != original:
                DRIVER.close()
                DRIVER.switch_to.window(original)
                DRIVER._quickfetch_original_tab = None
        elif key.startswith('close_tab'):
            close_tab()
        elif key.startswith('append'):
            append_url()
        elif key.startswith('macro'):
            if not run_actions(value):
                return False
        else:
            logger.error(f'"{key}" is not a valid action key. Skipping!')
    return True
