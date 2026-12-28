
import string
from shutil import copy
from quick_fetch import constants as const
from quick_fetch.exit_handler import clean_exit
import json5
from quick_fetch import logger

def load_instructions():
    if not const.INSTRUCTIONS_FILE.exists():
        logger.debug(
            f'"{const.INSTRUCTIONS_FILE.name}" does not exist. Attempting to copy example file...'
        )

        example_file = const.INSTRUCTIONS_FILE.parent / (
            const.INSTRUCTIONS_FILE.name + ".example"
        )

        if example_file.exists():
            copy(example_file, const.INSTRUCTIONS_FILE)
            logger.debug("Successfully copied example instructions file.")
        else:
            logger.error(f'"{example_file.name}" does not exist.')
            clean_exit()

    # --- Load JSON5 safely ---
    try:
        with open(const.INSTRUCTIONS_FILE, "r", encoding="utf-8") as file:
            data = json5.load(file)

    except ValueError as e:
        logger.error("Invalid instructions file syntax.")
        logger.error(str(e))
        clean_exit()  # ← exits program, never returns

    return data

def validate_instructions(data):
    if not isinstance(data, dict):
        raise ValueError("Top-level instructions must be an object")

    for mode, sections in data.items():
        if mode not in const.MODES:
            raise ValueError(f'Invalid mode "{mode}" (allowed: {const.MODES})')

        if not isinstance(sections, dict):
            raise ValueError(f'Mode "{mode}" must contain instruction sections')

        for name, config in sections.items():
            if not isinstance(config, dict):
                raise ValueError(f'Section "{name}" must be an object')

            if "output" not in config and mode == "manual":
                raise ValueError(f'"{name}" missing required "output"')