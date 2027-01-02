from contextlib import ExitStack, contextmanager

from keyboard import add_hotkey, on_press_key, parse_hotkey_combinations, remove_hotkey, unhook

from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.fetch import run_actions
from quick_fetch.page_navigator import click_navigator


def _bindings(hotkeys, profile):
    candidates = [(const.KEY_EXIT, hotkeys.get(const.KEY_EXIT, ""), None)]
    for key, group in ((const.KEY_DOWNLOAD_DIRECT, "direct"), (const.KEY_DOWNLOAD_INDIRECT, "indirect")):
        if group not in profile.actions:
            continue
        callback = lambda group=group: run_actions(profile.actions[group])
        if group in profile.bindings:
            candidates.extend((f"bindings.{group}", shortcut, callback) for shortcut in profile.bindings[group])
        else:
            candidates.append((key, hotkeys.get(key, ""), callback))
    for key, control in ((const.KEY_NEXT_PAGE, "page_next"), (const.KEY_PREVIOUS_PAGE, "page_prev")):
        if control in profile.pagination:
            callback = lambda control=control: click_navigator(profile.pagination[control])
            candidates.append((key, hotkeys.get(key, ""), callback))

    escape = parse_hotkey_combinations("esc")
    escape_codes = {code for combo in escape[0] for code in combo}
    shortcuts = []
    bindings = []
    for name, shortcut, callback in candidates:
        shortcut = shortcut.strip()
        if not shortcut:
            continue
        source = name if name.startswith("bindings.") else f"[Hotkeys] {name}"
        try:
            steps = parse_hotkey_combinations(shortcut)
        except ValueError as exc:
            raise ValueError(f"{source} has an invalid shortcut {shortcut!r}: {exc}") from exc
        if name == const.KEY_EXIT and steps == escape:
            continue
        if any(escape_codes.intersection(combo) for step in steps for combo in step):
            raise ValueError(f"{source} ({shortcut}) conflicts with Esc")
        for other, other_shortcut, other_steps in shortcuts:
            if all(set(step).intersection(other_step) for step, other_step in zip(steps, other_steps)):
                raise ValueError(f"{source} ({shortcut}) conflicts with {other} ({other_shortcut})")
        shortcuts.append((name, shortcut, steps))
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
