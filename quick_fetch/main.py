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
    stopping = Event()

    def enqueue(action):
        if action is None:
            stopping.set()
        elif stopping.is_set() or busy.is_set():
            return True  # Let the keystroke through when QuickFetch cannot run its action.
        pending.put(action)

    hotkeys = config.get_section(const.SECTION_HOTKEY)
    with register_hotkeys(hotkeys, profile, enqueue):
        logger.info("Awaiting input... Press ESC to exit.")
        while not stopping.is_set():
            try:
                action = pending.get(timeout=0.25)
            except Empty:
                continue
            if stopping.is_set():
                break
            busy.set()
            try:
                action()
            finally:
                busy.clear()
    return 0
