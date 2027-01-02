from queue import Empty, Queue
from threading import Event

from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.macro import run_macro


def run(mode, profile, config):
    if mode == "automatic":
        return run_macro()

    from quick_fetch.hotkeys import register_hotkeys

    pending = Queue()
    busy = Event()

    def enqueue(action):
        if action is not None and busy.is_set():
            return True  # Avoid retriggering an action with its own keystrokes.
        pending.put(action)

    hotkeys = config.get_section(const.SECTION_HOTKEY)
    with register_hotkeys(hotkeys, profile, enqueue):
        logger.info("Awaiting input... Press ESC to exit.")
        while True:
            try:
                action = pending.get(timeout=0.25)
            except Empty:
                continue
            if action is None:
                return 0
            busy.set()
            try:
                action()
            finally:
                busy.clear()
