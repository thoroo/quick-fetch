import argparse
import logging
import os
from collections import Counter
from tempfile import TemporaryDirectory

from colorama import Fore, init

import quick_fetch
from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.catalog import copy_to_custom, load_catalog
from quick_fetch.config import QuickFetchConfig
from quick_fetch.exit_handler import clean_exit
from quick_fetch.instructions import find_automatic_action


def _select(options, title, prompt, *, display=str):
    print(title)
    choices = list(options)
    for index, choice in enumerate(choices, 1):
        print(f"{index}. {display(choice)}")
    while True:
        try:
            index = int(input(prompt))
        except ValueError:
            index = 0
        if 1 <= index <= len(choices):
            return choices[index - 1]
        print("Invalid selection. Enter a number from the list.")


def _copy_instruction(entry):
    while True:
        filename = input("Custom recipe filename (Enter to cancel): ").strip()
        if not filename:
            return
        try:
            target = copy_to_custom(entry, filename)
        except FileExistsError:
            print("That filename is already in use. Enter a different name.")
        except ValueError as exc:
            print(exc)
        else:
            print(f"Copied to {target.relative_to(const.PROJECT_DIR)}")
            return


def _select_catalog_entry(entries, title, *, display):
    groups = {}
    options = []
    for entry in entries:
        if entry.group is None:
            options.append(entry)
        else:
            if entry.group not in groups:
                options.append(entry.group)
                groups[entry.group] = []
            groups[entry.group].append(entry)

    def display_option(option):
        if option is None:
            return "Back"
        if isinstance(option, str):
            return f"{option} >"
        return display(option)

    while True:
        choice = _select([*options, None], title, "Select instruction: ", display=display_option)
        if not isinstance(choice, str):
            return choice
        entry = _select([*groups[choice], None], f"\n{choice}", "Select instruction: ", display=display_option)
        if entry is not None:
            return entry


def _manage_instructions(settings, entries):
    while entries:
        def display(entry):
            status = "enabled" if entry.enabled else "disabled"
            return f"{entry.display_name} [{entry.mode.capitalize()}, {status}]"

        entry = _select_catalog_entry(entries, "\nManage instructions", display=display)
        if entry is None:
            return

        toggle = "Disable" if entry.enabled else "Enable"
        actions = [toggle]
        if entry.bundled:
            actions.extend(["Set destination", "Copy to custom"])
        print(f"Destination: {entry.profile.output}")
        action = _select([*actions, "Back"], entry.display_name, "Select action: ")
        if action == toggle:
            settings.save_instruction_setting(const.SECTION_ENABLED, entry.setting_key, str(not entry.enabled))
        elif action == "Set destination":
            destination = input("Destination (Enter to restore the bundled default): ").strip()
            settings.save_instruction_setting(const.SECTION_OUTPUTS, entry.setting_key, destination or None)
        elif action == "Copy to custom":
            _copy_instruction(entry)
        entries = load_catalog(settings)
    print("The catalog is empty. Add a JSON5 recipe under catalog/.")


def _select_instruction(entries, name):
    if name is None:
        counts = Counter(entry.display_name for entry in entries)

        def display(entry):
            if counts[entry.display_name] == 1:
                return entry.display_name
            return f"{entry.display_name} [{entry.setting_key}]"

        return _select_catalog_entry(entries, "\nWhich instruction should be used?", display=display)

    matches = [entry for entry in entries if name in (entry.display_name, entry.setting_key)]
    if not matches:
        matches = [entry for entry in entries if name == entry.name]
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
                raise ValueError("No profiles configured. Add a JSON5 recipe under catalog/.")
            for entry in entries:
                _validate_profile_paths(entry.mode, entry.display_name, entry.profile)
            print(f"Configuration valid. Checked {len(entries)} profile(s).")
            return 0

        while True:
            enabled = [entry for entry in entries if entry.enabled]
            modes = [mode for mode in const.MODES if any(entry.mode == mode for entry in enabled)]
            if not modes and not (preview or args.mode):
                print("No instructions are enabled.")
            if args.mode:
                mode = args.mode
            elif preview:
                if not modes:
                    raise ValueError("No instructions are enabled.")
                mode = _select([*modes, "Exit"], "Which mode should be used?", "Select mode: ",
                               display=str.capitalize)
            else:
                mode = _select([*modes, "Manage instructions", "Exit"], "QuickFetch", "Select option: ",
                               display=lambda option: option.capitalize() if option in const.MODES else option)
            if mode == "Exit":
                return 0
            if mode == "Manage instructions":
                _manage_instructions(CONFIG, entries)
                entries = load_catalog(CONFIG)
                continue

            choices = [entry for entry in enabled if entry.mode == mode]
            if not choices:
                raise ValueError(f"No enabled profiles for {mode} mode")
            entry = _select_instruction(choices, args.profile)
            if entry is not None:
                break
            if args.profile is not None:
                raise ValueError(f'No enabled profile named "{args.profile}" in {mode} mode')
            if args.mode is not None:
                return 0

        name, profile = entry.display_name, entry.profile
        _validate_profile_paths(mode, name, profile)
        if args.dry_run:
            _preview(mode, name, profile)
            return 0

        init(convert=True)
        logger.setLevel(log_level)
        logging.getLogger("selenium.webdriver.remote.remote_connection").setLevel(log_level)
        logger.info(f"{Fore.CYAN}QuickFetch{Fore.WHITE} {quick_fetch.__version__}")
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
