from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_DIR / 'config.ini'
CATALOG_DIR = PROJECT_DIR / 'catalog'

SECTION_GENERAL = 'General'
SECTION_ENABLED = 'EnabledInstructions'
SECTION_OUTPUTS = 'BundledOutputs'
KEY_SOUND = 'ThemeSound'
KEY_LOG_LEVEL = 'LogLevel'
KEY_DOWNLOAD_TIMEOUT = 'Timeout'

SECTION_HOTKEY = 'Hotkeys'
KEY_EXIT = 'Exit'
KEY_DOWNLOAD_DIRECT = 'DirectDownload'
KEY_DOWNLOAD_INDIRECT = 'IndirectDownload'
KEY_NEXT_PAGE = 'NextPage'
KEY_PREVIOUS_PAGE = 'PreviousPage'

MODES = [
    'manual',
    'automatic'
]

PARAMETERS = [
    'output_file',
    'output_folder',
    'check_against_dir',
    'page_next',
    'page_prev',
    'direct',
    'indirect',
    'input_file',
    'save_from_url'
]

ACTIONS = [
    'click',
    'gatekeeper',
    'url_from_mouse',
    'url_from_window',
    'move_to_url',
    'get_metadata',
    'download',
    'macro',
    'append'
]

FORMATS = [    
    'format',
    'add-prefix',
    'add-suffix'
]

DOWNLOAD_PARAM = [
    'method',
    'xpath',
    'attr',
    'rename_file'
]

KEYBOARD_KEYS = [
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "a",
    "b",
    "c",
    "d",
    "e",
    "f",
    "g",
    "h",
    "i",
    "j",
    "k",
    "l",
    "m",
    "n",
    "o",
    "p",
    "q",
    "r",
    "s",
    "t",
    "u",
    "v",
    "w",
    "x",
    "y",
    "z",
    "altleft",
    "altright",
    "backspace",
    "capslock",
    "ctrlleft",
    "ctrlright",
    "del",
    "delete",
    "down",
    "f1",
    "f10",
    "f11",
    "f12",
    "f13",
    "f14",
    "f15",
    "f16",
    "f17",
    "f18",
    "f19",
    "f2",
    "f20",
    "f21",
    "f22",
    "f23",
    "f24",
    "f3",
    "f4",
    "f5",
    "f6",
    "f7",
    "f8",
    "f9",
    "home",
    "left",
    "num0",
    "num1",
    "num2",
    "num3",
    "num4",
    "num5",
    "num6",
    "num7",
    "num8",
    "num9",
    "numlock",
    "pagedown",
    "pageup",
    "pause",
    "pgdn",
    "pgup",
    "printscreen",
    "prntscrn",
    "prtsc",
    "prtscr",
    "return",
    "right",
    "shift",
    "shiftleft",
    "shiftright",
    "space",
    "up",
    "win",
    "winleft",
    "winright"
]
