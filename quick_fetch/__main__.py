import logging
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from colorama import Fore, init

import quick_fetch
from quick_fetch import config
from quick_fetch import constants as const
from quick_fetch import logger
from quick_fetch.driver import create_driver
from quick_fetch.exit_handler import clean_exit
from quick_fetch.file import build_stem_index
from quick_fetch.hotkeys import register_hotkeys
from quick_fetch.instructions import load_instructions
from quick_fetch.main import run
from quick_fetch.sound import setup_sound


if __name__ == "__main__":
    """Entry point of the application. All setup is done here first."""
    logger.info(f"{Fore.CYAN}QuickFetch{Fore.WHITE} {quick_fetch.__version__}")

    global CONFIG
    global TEMP_DIR
    global OUTPUT_TARGET
    global CHECK_AGAINST_DIR
    global CHECK_AGAINST_STEMS
    global DRIVER
    global USE_SOUND
    global INSTRUCTIONS
    global INPUT_TARGET

    CONFIG = config.QuickFetchConfig()

    # helps rich logger to properly output colors
    init(convert=True)

    log_level = CONFIG.read_general(const.KEY_LOG_LEVEL)
    is_headless = log_level == "DEBUG"

    logging.getLogger("rich").setLevel(log_level)
    logging.getLogger("selenium.webdriver.remote.remote_connection").setLevel(log_level)

    USE_SOUND = setup_sound()

    instructions = load_instructions()

    # -------- MODE SELECTION --------
    print("Which mode should be used?")
    modes = list(instructions.keys())
    for i, m in enumerate(modes, 1):
        print(f"{i}. {m}")

    while True:
        choice = input("Select mode: ").strip()
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(modes):
                chosen_mode = modes[idx - 1]
                break
        print("Invalid selection. Enter a number from the list.")

    # -------- INSTRUCTION SELECTION --------
    print("\nWhich instruction should be used?")
    sections = list(instructions[chosen_mode].keys())
    for i, s in enumerate(sections, 1):
        print(f"{i}. {s}")

    while True:
        choice = input("Select instruction: ").strip()
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(sections):
                chosen_section = sections[idx - 1]
                break
        print("Invalid selection. Enter a number from the list.")

    INSTRUCTIONS = instructions[chosen_mode].get(chosen_section)

    # Optional per-instruction path
    CHECK_AGAINST_DIR = INSTRUCTIONS.get("check_against_dir") or None
    if CHECK_AGAINST_DIR and "%USERPROFILE%" in CHECK_AGAINST_DIR:
        CHECK_AGAINST_DIR = CHECK_AGAINST_DIR.replace("%USERPROFILE%", os.environ["USERPROFILE"])
    if CHECK_AGAINST_DIR:
        CHECK_AGAINST_DIR = str(Path(CHECK_AGAINST_DIR))

    # Build cached stem index for fast duplicate checks
    CHECK_AGAINST_STEMS = set()
    if CHECK_AGAINST_DIR:
        logger.info("Building check directory stem index...")
        start = time.time()
        CHECK_AGAINST_STEMS = build_stem_index(CHECK_AGAINST_DIR)
        elapsed = time.time() - start
        logger.info(
            f"Built stem index with {len(CHECK_AGAINST_STEMS)} entries in {elapsed:.2f}s"
        )

    if chosen_mode == "manual":
        output = INSTRUCTIONS.get("output")
        if output and "%USERPROFILE%" in output:
            output = output.replace("%USERPROFILE%", os.environ["USERPROFILE"])

        if output and os.path.isdir(output):
            OUTPUT_TARGET = output.replace("/", "\\")
            if not os.path.exists(OUTPUT_TARGET):
                Path(OUTPUT_TARGET).mkdir(parents=True, exist_ok=True)
                logger.debug("Successfully created output folder.")
        elif output and os.path.isfile(output):
            OUTPUT_TARGET = output
            if not os.path.exists(OUTPUT_TARGET):
                with open(OUTPUT_TARGET, "w") as f:
                    pass
                logger.debug("Successfully created output file.")
        else:
            logger.error("No valid output is set. Exiting.")
            clean_exit()

        logger.info(f'Output set to: "{OUTPUT_TARGET}"')

        hotkeys = CONFIG.get_section(const.SECTION_HOTKEY)
        register_hotkeys(hotkeys)

    elif chosen_mode == "automatic":
        INPUT_TARGET = INSTRUCTIONS.get("input_file")
        output = INSTRUCTIONS.get("output")

        if not output:
            logger.error("No output path set for automatic mode.")
            clean_exit()

        if os.path.isdir(output):
            OUTPUT_TARGET = output
        else:
            Path(output).mkdir(parents=True, exist_ok=True)
            OUTPUT_TARGET = output

        INSTRUCTIONS.pop("input_file", None)

    TEMP_DIR = TemporaryDirectory()
    DRIVER = create_driver(TEMP_DIR.name, headless=is_headless)

    try:
        run(mode=chosen_mode)
    finally:
        clean_exit()