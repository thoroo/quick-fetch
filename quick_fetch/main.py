from queue import Empty, Queue

from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.macro import run_macro


def run(mode):
    if mode == "automatic":
        return run_macro()

    import keyboard

    from quick_fetch.hotkeys import register_hotkeys
    from __main__ import CONFIG

    shutdown = Queue()
    hotkeys = CONFIG.get_section(const.SECTION_HOTKEY)
    escape = keyboard.on_press_key("esc", lambda _event: shutdown.put(None))
    try:
        with register_hotkeys(hotkeys, lambda: shutdown.put(None), shutdown.put):
            logger.info("Awaiting input... Press ESC to exit.")
            while True:
                try:
                    error = shutdown.get(timeout=0.25)
                except Empty:
                    continue
                if error is not None:
                    raise error
                return 0
    finally:
        keyboard.unhook(escape)
