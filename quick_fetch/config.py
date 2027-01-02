import logging
import os
from ast import literal_eval
from configparser import ConfigParser, Error as ConfigError
from pathlib import Path
from tempfile import NamedTemporaryFile

from quick_fetch import constants as const


DEFAULT_CONFIG = {
    const.SECTION_GENERAL: {
        const.KEY_SOUND: "big-sur",
        const.KEY_LOG_LEVEL: "INFO",
        const.KEY_DOWNLOAD_TIMEOUT: "120",
    },
    const.SECTION_HOTKEY: {
        const.KEY_EXIT: "f4",
        const.KEY_DOWNLOAD_DIRECT: "home",
        const.KEY_DOWNLOAD_INDIRECT: "end",
        const.KEY_NEXT_PAGE: "right",
        const.KEY_PREVIOUS_PAGE: "left",
    },
}


class QuickFetchConfig(ConfigParser):
    """Provides global access to loaded configuration options as a ConfigParser subclass."""

    def __init__(self, *, create=True):
        super().__init__(interpolation=None)
        self.optionxform = str  # enables case-sensitive keys
        path = const.CONFIG_FILE
        try:
            file = path.open(encoding="utf-8")
        except FileNotFoundError:
            self.read_dict(DEFAULT_CONFIG)
            if not create:
                return
            try:
                self._write_config(replace=False)
                return
            except FileExistsError:
                # Another launch already created the settings file.
                self.clear()
                file = path.open(encoding="utf-8")

        with file:
            self.read_file(file)

    def save_instruction_setting(self, section, key, value):
        if not self.has_section(section):
            self.add_section(section)
        if value is None:
            self.remove_option(section, key)
        else:
            self.set(section, key, value)

        self._write_config(replace=True)

    def _write_config(self, *, replace):
        file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=const.CONFIG_FILE.parent,
                                  prefix=".quick-fetch-", suffix=".tmp", delete=False)
        temporary = Path(file.name)
        try:
            with file:
                self.write(file)
            if replace:
                os.replace(temporary, const.CONFIG_FILE)
            elif os.name == "nt":
                os.rename(temporary, const.CONFIG_FILE)
            else:
                os.link(temporary, const.CONFIG_FILE)
        finally:
            temporary.unlink(missing_ok=True)

    def validate(self):
        section = const.SECTION_GENERAL
        level = self.get(section, const.KEY_LOG_LEVEL, fallback="").strip().upper()
        if not level or not isinstance(logging.getLevelName(level), int):
            raise ValueError(f"[{section}] {const.KEY_LOG_LEVEL} must be a logging level")
        if not self.get(section, const.KEY_SOUND, fallback="").strip():
            raise ValueError(f"[{section}] {const.KEY_SOUND} must specify a sound theme or None")
        self.read_download_timeout()
        return level

    def read_general(self, key):
        """Get values for keys present in the General section of the config"""
        value = self.get(const.SECTION_GENERAL, key)

        # ensures that booleans are read as such and not as strings
        list = ['False', 'True']
        if any(element in value for element in list):
            value = literal_eval(value)    
        return value

    def read_hotkey(self, key):
        """Get values for keys present in the Hotkey section of the config"""
        return self.get(const.SECTION_HOTKEY, key)

    def read_download_timeout(self):
        """Return the browser download timeout in whole seconds."""
        section = const.SECTION_GENERAL
        key = const.KEY_DOWNLOAD_TIMEOUT
        error = f"[{section}] {key} must be a positive whole number of seconds"
        try:
            timeout = self.getint(section, key)
        except (ConfigError, ValueError) as exc:
            raise ValueError(error) from exc
        if timeout <= 0:
            raise ValueError(error)
        return timeout
    
    def get_section(self, section):
        """Get all items present in a section of the config"""
        return dict(self.items(section)) if self.has_section(section) else {}
