from configparser import ConfigParser, Error as ConfigError
from ast import literal_eval
from shutil import copy

from quick_fetch import logger
from quick_fetch import constants as const
from quick_fetch.exit_handler import clean_exit

class QuickFetchConfig(ConfigParser):
    """Provides global access to loaded configuration options as a ConfigParser subclass."""

    def __init__(self) -> None:
        super(ConfigParser, self).__init__()

        if not const.CONFIG_FILE.exists():
            logger.debug(f"'{const.CONFIG_FILE.name}' does not exist. Attempting to copy example file...")
            example_file = const.CONFIG_FILE.parent / (const.CONFIG_FILE.name + '.example')

            if example_file.exists():
                copy(example_file, const.CONFIG_FILE)
                logger.debug("Successfully copied example config file.")
            else:
                logger.error(f"'{example_file.name}' does not exist.")
                clean_exit()

        self.optionxform = str # enables case-sensitive keys
        self._read_config()
        #self._validate_config()
       
    def _read_config(self):
        """Attempt reading the config"""
        try:
            self.read(const.CONFIG_FILE)
        except OSError as err:
            raise Exception("Error reading configuration file.. ") from err
        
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
