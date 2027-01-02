from contextlib import ExitStack, contextmanager

from keyboard import add_hotkey, remove_hotkey

from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch import page_navigator
from quick_fetch.fetch import go_fetch


@contextmanager
def register_hotkeys(hotkeys, on_exit, on_error):
    """Scope the hotkeys to the session and propagate callback failures."""
    def invoke(callback):
        try:
            callback()
        except Exception as exc:
            on_error(exc)

    callbacks = {
        const.KEY_EXIT: on_exit,
        const.KEY_DOWNLOAD_DIRECT: lambda: go_fetch("direct"),
        const.KEY_DOWNLOAD_INDIRECT: lambda: go_fetch("indirect"),
        const.KEY_NEXT_PAGE: page_navigator.get_next_page,
        const.KEY_PREVIOUS_PAGE: page_navigator.get_previous_page,
    }
    with ExitStack() as cleanup:
        for name, callback in callbacks.items():
            handle = add_hotkey(
                hotkeys[name], lambda callback=callback: invoke(callback),
                suppress=True, trigger_on_release=True,
            )
            cleanup.callback(remove_hotkey, handle)
        logger.debug("Hotkeys have been registered!")
        yield
