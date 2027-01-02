from contextlib import ExitStack, contextmanager

from keyboard import add_hotkey, on_press_key, parse_hotkey_combinations, remove_hotkey, unhook

from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.fetch import run_actions
from quick_fetch.page_navigator import click_navigator


def _bindings(hotkeys, profile):
    callbacks = {const.KEY_EXIT: None}
    for key, group in ((const.KEY_DOWNLOAD_DIRECT, "direct"), (const.KEY_DOWNLOAD_INDIRECT, "indirect")):
        if group in profile.actions:
            callbacks[key] = lambda group=group: run_actions(profile.actions[group])
    for key, control in ((const.KEY_NEXT_PAGE, "page_next"), (const.KEY_PREVIOUS_PAGE, "page_prev")):
        if control in profile.pagination:
            callbacks[key] = lambda control=control: click_navigator(profile.pagination[control])

    escape = parse_hotkey_combinations("esc")
    escape_codes = {code for combo in escape[0] for code in combo}
    shortcuts = {}
    bindings = []
    for name, callback in callbacks.items():
        shortcut = hotkeys.get(name, "").strip()
        if not shortcut:
            continue
        try:
            steps = parse_hotkey_combinations(shortcut)
        except ValueError as exc:
            raise ValueError(f"[Hotkeys] {name} has an invalid shortcut {shortcut!r}: {exc}") from exc
        if name == const.KEY_EXIT and steps == escape:
            continue
        if any(escape_codes.intersection(combo) for step in steps for combo in step):
            raise ValueError(f"[Hotkeys] {name} ({shortcut}) conflicts with Esc")
        for other, other_steps in shortcuts.items():
            if all(set(step).intersection(other_step) for step, other_step in zip(steps, other_steps)):
                raise ValueError(f"[Hotkeys] {name} ({shortcut}) conflicts with {other}")
        shortcuts[name] = steps
        bindings.append((shortcut, callback))
    return bindings


@contextmanager
def register_hotkeys(hotkeys, profile, enqueue):
    """Scope the active profile's shortcuts to the initialized session."""
    bindings = _bindings(hotkeys, profile)
    with ExitStack() as cleanup:
        escape = on_press_key("esc", lambda _event: enqueue(None))
        cleanup.callback(unhook, escape)
        for shortcut, callback in bindings:
            handle = add_hotkey(
                shortcut, lambda callback=callback: enqueue(callback),
                suppress=True, trigger_on_release=True,
            )
            cleanup.callback(remove_hotkey, handle)
        logger.debug("Hotkeys have been registered!")
        yield
