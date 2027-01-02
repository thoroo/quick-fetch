import logging
from ast import literal_eval
from configparser import ConfigParser, Error as ConfigError
from shutil import copyfile

from quick_fetch import constants as const


class QuickFetchConfig(ConfigParser):
    """Provides global access to loaded configuration options as a ConfigParser subclass."""

    def __init__(self, *, create=True):
        super().__init__()
        self.optionxform = str  # enables case-sensitive keys
        path = const.CONFIG_FILE
        if not path.exists():
            example = path.with_suffix(path.suffix + ".example")
            if not example.is_file():
                raise FileNotFoundError(f"Missing configuration file {path} and template {example}")
            if create:
                copyfile(example, path)
            else:
                path = example
        with path.open(encoding="utf-8") as file:
            self.read_file(file)

    def validate(self, *, manual):
        section = const.SECTION_GENERAL
        level = self.get(section, const.KEY_LOG_LEVEL, fallback="").strip().upper()
        if not level or not isinstance(logging.getLevelName(level), int):
            raise ValueError(f"[{section}] {const.KEY_LOG_LEVEL} must be a logging level")
        if not self.get(section, const.KEY_SOUND, fallback="").strip():
            raise ValueError(f"[{section}] {const.KEY_SOUND} must specify a sound theme or None")
        self.read_download_timeout()
        if manual:
            section = const.SECTION_HOTKEY
            for key in (const.KEY_EXIT, const.KEY_DOWNLOAD_DIRECT, const.KEY_DOWNLOAD_INDIRECT,
                        const.KEY_NEXT_PAGE, const.KEY_PREVIOUS_PAGE):
                if not self.get(section, key, fallback="").strip():
                    raise ValueError(f"[{section}] {key} must specify a hotkey")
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
        return dict(self.items(section))
