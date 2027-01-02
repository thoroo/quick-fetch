import argparse
import logging
import os
from tempfile import TemporaryDirectory

from colorama import Fore, init

import quick_fetch
from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.config import QuickFetchConfig
from quick_fetch.exit_handler import clean_exit
from quick_fetch.instructions import find_automatic_action, load_instructions, validate_instructions


def _select(options, title, prompt):
    print(title)
    choices = list(options)
    for index, choice in enumerate(choices, 1):
        print(f"{index}. {choice}")
    while True:
        try:
            index = int(input(prompt))
        except ValueError:
            index = 0
        if 1 <= index <= len(choices):
            return choices[index - 1]
        print("Invalid selection. Enter a number from the list.")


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
        profiles = validate_instructions(load_instructions(create=not preview))
        log_level = CONFIG.validate()
        if args.check_config:
            for mode, sections in profiles.items():
                for name, profile in sections.items():
                    _validate_profile_paths(mode, name, profile)
            print(f"Configuration valid. Checked {sum(map(len, profiles.values()))} profile(s).")
            return 0

        mode = args.mode or _select(profiles, "Which mode should be used?", "Select mode: ")
        if mode not in profiles:
            raise ValueError(f"No profiles configured for {mode} mode")
        name = args.profile
        if name is None:
            name = _select(profiles[mode], "\nWhich instruction should be used?", "Select instruction: ")
        if name not in profiles[mode]:
            raise ValueError(f'No profile named "{name}" in {mode} mode')
        profile = profiles[mode][name]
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
