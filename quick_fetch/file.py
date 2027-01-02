import os
from pathlib import Path
import shutil
from zipfile import ZipFile

import chime
from colorama import Fore

from quick_fetch import constants as const
from quick_fetch import logger


def file_exists(file_path):
    from __main__ import USE_SOUND

    if os.path.exists(file_path):
        logger.warning('File already exists! Skipping..')
        if USE_SOUND:
            chime.warning()
        return True
    return False


def build_stem_index(directory):
    """
    Build a set of filename stems for fast lookup.
    Extension is ignored.
    Uses os.scandir() for better performance on large directories.
    """
    search_dir = Path(directory)
    if not search_dir.exists():
        return set()

    stems = set()
    try:
        with os.scandir(search_dir) as entries:
            for entry in entries:
                if entry.is_file():
                    stems.add(Path(entry.name).stem)
    except Exception as e:
        logger.error(f"Failed to build stem index from {directory}: {e}")
        return set()

    return stems


def file_exists_in_stem_index(file_path, stem_index):
    """
    Check membership in a prebuilt stem set.
    """
    from __main__ import USE_SOUND

    if not stem_index:
        return False

    file_stem = Path(file_path).stem

    if file_stem in stem_index:
        logger.warning(
            f'File already exists in check directory (stem match): {file_stem}. Skipping..'
        )
        if USE_SOUND:
            chime.warning()
        return True

    return False


def build_filename(str):
    from __main__ import CONFIG
    prefix = CONFIG.read_general(const.KEY_PREFIX)
    suffix = CONFIG.read_general(const.KEY_SUFFIX)
    filename = prefix + str + suffix
    return filename


def is_downloaded():
    from __main__ import TEMP_DIR, USE_SOUND

    if len(os.listdir(TEMP_DIR.name)) == 0:
        logger.error(
            f'Download was not able to start! Most likely a {Fore.RED}"404 Not Found"{Fore.WHITE}. {Fore.YELLOW}Skipping!{Fore.WHITE}'
        )
        if USE_SOUND:
            chime.error()
        return False
    return True


def get_downloaded_file():
    from __main__ import TEMP_DIR
    return Path(TEMP_DIR.name, os.listdir(TEMP_DIR.name)[0])


def unzip_downloaded(archive, output_directory):
    destination = Path(output_directory) / archive.stem
    with ZipFile(archive) as zip_file:
        # Claim the destination before extracting so overlapping actions
        # cannot write into the same directory.
        destination.mkdir()
        try:
            zip_file.extractall(destination)
        except BaseException:
            shutil.rmtree(destination)
            raise


def move_downloaded():
    from __main__ import TEMP_DIR, OUTPUT_DIR
    shutil.move(src=TEMP_DIR, dst=OUTPUT_DIR)
