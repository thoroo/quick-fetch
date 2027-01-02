import argparse
import logging
import os
from collections import Counter
from tempfile import TemporaryDirectory

import quick_fetch
from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.catalog import copy_to_custom, load_catalog
from quick_fetch.config import QuickFetchConfig
from quick_fetch.console_menu import ConsoleMenu
from quick_fetch.exit_handler import clean_exit
from quick_fetch.instructions import find_automatic_action


def _copy_instruction(entry):
    while True:
        filename = input("Custom instruction filename (Enter to cancel): ").strip()
        if not filename:
            return
        try:
            target = copy_to_custom(entry, filename)
        except FileExistsError:
            print("That filename is already in use. Enter a different name.")
        except ValueError as exc:
            print(exc)
        else:
            return f"Copied to {target.relative_to(const.PROJECT_DIR)}"


def _instruction_label(entry):
    if entry.group:
        group = entry.group.casefold()
        label = entry.label.strip().casefold()
        if label != group and not label.startswith(f"{group} "):
            return f"{entry.group} / {entry.display_name}"
    return entry.display_name


def _select_catalog_entry(menu, entries, title, *, manage=False, detail=None, selected_key=None):
    labels = {}
    for entry in entries:
        label = _instruction_label(entry)
        if manage:
            status = "enabled" if entry.enabled else "disabled"
            label = f"{label} [{entry.mode.capitalize()}, {status}]"
        labels[entry.setting_key] = label
    counts = Counter(labels.values())

    def display_option(option):
        if option is None:
            return "Back"
        label = labels[option.setting_key]
        return f"{label} [{option.setting_key}]" if counts[label] > 1 else label

    selected = next((index for index, entry in enumerate(entries) if entry.setting_key == selected_key), 0)
    return menu.select([*entries, None], title, "Select instruction: ", display=display_option,
                       detail=detail, selected=selected)


def _manage_instructions(menu, settings, entries):
    selected_key = detail = None
    while True:
        entry = _select_catalog_entry(
            menu, entries, "QuickFetch / Manage instructions", manage=True, selected_key=selected_key,
            detail=detail if entries else "The catalog is empty. Add a JSON5 instruction under catalog/.",
        )
        if entry is None:
            return

        selected_key = entry.setting_key
        detail = None
        toggle = "Disable" if entry.enabled else "Enable"
        actions = [toggle]
        if entry.bundled:
            actions.append("Copy to custom")
        action = menu.select([*actions, "Back"], f"Manage instructions / {_instruction_label(entry)}",
                             "Select action: ", detail=f"Destination: {entry.profile.output}")
        if action == toggle:
            settings.save_instruction_setting(const.SECTION_ENABLED, entry.setting_key, str(not entry.enabled))
        elif action == "Copy to custom":
            detail = _copy_instruction(entry)
        else:
            continue
        entries = load_catalog(settings)


def _select_instruction(menu, entries, mode, name):
    if name is None:
        return _select_catalog_entry(menu, entries, f"QuickFetch / {mode.capitalize()}")

    matches = [entry for entry in entries if name in (entry.display_name, entry.setting_key)]
    if not matches:
        matches = [entry for entry in entries if name == entry.name]
    if not matches:
        matches = [entry for entry in entries if entry.group and name == f"{entry.group} / {entry.display_name}"]
    if len(matches) > 1:
        alternatives = ", ".join(entry.setting_key for entry in matches)
        raise ValueError(f'Profile "{name}" is ambiguous. Use one of these identifiers: {alternatives}')
    return matches[0] if matches else None


def _validate_profile_paths(mode, name, profile):
    try:
        profile.validate_paths()
    except (OSError, ValueError) as exc:
        raise ValueError(f"{mode}/{name}: {exc}") from exc


def _preview(mode, name, profile):
    print(f"Profile: {mode}/{name}")
    exists = "existing" if profile.output.exists() else "will create"
    print(f"Output: {profile.output} ({profile.output_kind}, {exists})")
    if profile.input_file:
        print(f"Input queue: {profile.input_file}")
    if profile.check_against_dir:
        print(f"Check for existing downloads in: {profile.check_against_dir}")
    if mode == "manual":
        for key, image in profile.pagination.items():
            print(f"{key}: {image}")
        for group in ("direct", "indirect"):
            if group in profile.actions:
                print(f"{group.capitalize()} actions:")
                for key, value in profile.actions[group].items():
                    print(f"  {key}: {value!r}")
    else:
        action = find_automatic_action(profile.actions)
        print(f"Download images with XPath {action['xpath']!r} and attribute {action.get('attr', 'src')!r}")


def _run_profile(mode, profile, log_level):
    global DRIVER, TEMP_DIR, INSTRUCTIONS, USE_SOUND
    global INPUT_TARGET, OUTPUT_TARGET, CHECK_AGAINST_STEMS

    from quick_fetch.driver import create_driver, start_debug_chrome
    from quick_fetch.file import build_stem_index
    from quick_fetch.main import run
    from quick_fetch.sound import setup_sound

    INPUT_TARGET = profile.input_file
    OUTPUT_TARGET = profile.output
    INSTRUCTIONS = profile.actions
    CHECK_AGAINST_STEMS = set()
    DRIVER = TEMP_DIR = None
    try:
        try:
            profile.prepare_output()
        except OSError as exc:
            raise OSError(f"Cannot prepare output {OUTPUT_TARGET}: {exc}") from exc
        logger.info(f'Output set to "{OUTPUT_TARGET}"')
        if profile.check_against_dir:
            CHECK_AGAINST_STEMS = build_stem_index(profile.check_against_dir)
            logger.info(f"Indexed {len(CHECK_AGAINST_STEMS)} filename stems for duplicate checks")

        USE_SOUND = setup_sound()
        TEMP_DIR = TemporaryDirectory()
        if os.name == "nt" and os.environ.get("QUICK_FETCH_WINDOWS_LAUNCHER") == "1":
            start_debug_chrome()
        DRIVER = create_driver(TEMP_DIR.name, headless=log_level == "DEBUG")
        return run(mode, profile, CONFIG)
    finally:
        clean_exit(DRIVER, TEMP_DIR)


def main(argv=None):
    global CONFIG

    parser = argparse.ArgumentParser(description="Download files using a QuickFetch profile.")
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--check-config", action="store_true", help="validate configuration and all profiles")
    command.add_argument("--dry-run", action="store_true", help="preview a profile without executing it")
    parser.add_argument("--mode", choices=const.MODES, help="select the mode")
    parser.add_argument("--profile", help="select a profile by name (requires --mode)")
    args = parser.parse_args(argv)
    if args.profile is not None and args.mode is None:
        parser.error("--profile requires --mode")
    if args.check_config and (args.mode is not None or args.profile is not None):
        parser.error("--check-config checks all profiles")

    try:
        preview = args.check_config or args.dry_run
        CONFIG = QuickFetchConfig(create=not preview)
        log_level = CONFIG.validate()
        entries = load_catalog(CONFIG)
        if args.check_config:
            if not entries:
                raise ValueError("No profiles configured. Add a JSON5 instruction under catalog/.")
            for entry in entries:
                _validate_profile_paths(entry.mode, entry.display_name, entry.profile)
            print(f"Configuration valid. Checked {len(entries)} profile(s).")
            return 0

        menu = ConsoleMenu()
        selected = 0
        while True:
            enabled = [entry for entry in entries if entry.enabled]
            modes = [mode for mode in const.MODES if any(entry.mode == mode for entry in enabled)]
            if args.mode:
                mode = args.mode
            elif preview:
                if not modes:
                    raise ValueError("No instructions are enabled.")
                mode = menu.select([*modes, "Exit"], "QuickFetch / Dry run", "Select mode: ",
                                   display=str.capitalize, selected=selected)
            else:
                options = [*modes, "Manage instructions", "Exit"]
                mode = menu.select(options, "QuickFetch", "Select option: ", selected=selected,
                                   display=lambda option: option.capitalize() if option in const.MODES else option,
                                   detail=None if modes else "No instructions are enabled.")
            if mode == "Exit":
                return 0
            if mode == "Manage instructions":
                _manage_instructions(menu, CONFIG, entries)
                entries = load_catalog(CONFIG)
                selected = len({entry.mode for entry in entries if entry.enabled})
                continue

            choices = [entry for entry in enabled if entry.mode == mode]
            if not choices:
                raise ValueError(f"No enabled profiles for {mode} mode")
            entry = _select_instruction(menu, choices, mode, args.profile)
            if entry is not None:
                break
            if args.profile is not None:
                raise ValueError(f'No enabled profile named "{args.profile}" in {mode} mode')
            if args.mode is not None:
                return 0
            selected = modes.index(mode)

        if args.profile is None:
            menu.clear()
        name, profile = entry.display_name, entry.profile
        _validate_profile_paths(mode, name, profile)
        if args.dry_run:
            _preview(mode, name, profile)
            return 0

        logger.setLevel(log_level)
        logging.getLogger("selenium.webdriver.remote.remote_connection").setLevel(log_level)
        logger.info("QuickFetch %s | %s / %s", quick_fetch.__version__, mode.capitalize(), _instruction_label(entry))
        return _run_profile(mode, profile, log_level)
    except EOFError:
        logger.error("Input ended during profile selection. Use --mode and --profile to select a profile.")
        return 2
    except KeyboardInterrupt:
        logger.info("QuickFetch interrupted.")
        return 130
    except Exception as exc:
        logger.error(f"QuickFetch failed: {exc}")
        logger.debug("Error details", exc_info=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
