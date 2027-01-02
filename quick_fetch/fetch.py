from quick_fetch import logger
from quick_fetch.download import download
from quick_fetch.driver import element_exist
#from quick_fetch.login import login
from quick_fetch.macro import run_macro
from quick_fetch.page_navigator import click_on_page
from quick_fetch.url_handler import append_url
from quick_fetch.url_handler import get_url_from_window, get_url_from_mouse, move_to_url, close_tab

def go_fetch(mode):
    from __main__ import INSTRUCTIONS
    logger.info('Input registered!')

    actions = INSTRUCTIONS.get(mode, {})
    logger.debug(f"Instructions are:\n{actions}")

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
                return
        elif key.startswith('gatekeeper'):
            if element_exist(value):
                click_on_page(value)
        #elif key.startswith('login'):
        #    if element_exist(value):
        #        login()
        elif key.startswith('download'):
            download(value)

            # --- Auto-close tab if opened by move_to_url ---
            from __main__ import DRIVER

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
            run_macro(value)
        else:
            logger.error(f'"{key}" is not a valid action key. Skipping!')

def run_actions(params):
    for key, value in set.items():
        if key.startswith('click'):
            click_on_page(value)
        elif key.startswith('url_from_mouse'):
            get_url_from_mouse(value)
        elif key.startswith('url_from_window'):
            get_url_from_window()
        elif key.startswith('move_to_url'):
            move_to_url()
        elif key.startswith('gatekeeper'):
            if element_exist(value):
                click_on_page(value)
        elif key.startswith('download'):
            download(value)
        elif key.startswith('close_tab'):
            close_tab()
        elif key.startswith('append'):
            append_url()
        elif key.startswith('macro'):
            run_macro(value)
        else:
            logger.error(f'"{key}" is not a valid action key. Skipping!')