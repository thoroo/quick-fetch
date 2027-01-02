import os
import sys
from contextlib import contextmanager
from time import monotonic, sleep

from rich.console import Console


NUMBER_TIMEOUT = 0.75


@contextmanager
def _key_reader():
    if os.name == "nt":
        from msvcrt import kbhit

        from readchar import key, readkey

        names = {key.UP: "KEY_UP", key.DOWN: "KEY_DOWN", key.ESC: "KEY_ESCAPE",
                 key.ENTER: "KEY_ENTER", key.BACKSPACE: "KEY_BACKSPACE"}

        def read_key(timeout=None):
            if timeout is not None:
                deadline = monotonic() + timeout
                while not kbhit():
                    if monotonic() >= deadline:
                        return None
                    sleep(0.01)
            pressed = readkey()
            return names.get(pressed, pressed)

        yield read_key
    else:
        from blessed import Terminal

        terminal = Terminal()

        def read_key(timeout=None):
            pressed = terminal.inkey(timeout=timeout, esc_delay=0.1)
            if not pressed:
                if timeout is not None:
                    return None
                raise EOFError
            return pressed.name or str(pressed)

        with terminal.cbreak():
            yield read_key


class ConsoleMenu:
    def __init__(self):
        self.console = Console()
        self.interactive = (
            sys.stdin.isatty() and sys.stdout.isatty()
            and self.console.is_terminal and not self.console.is_dumb_terminal
        )

    def clear(self):
        if self.interactive:
            self.console.clear()

    def select(self, options, title, prompt, *, display=str, detail=None, selected=0):
        labels = [display(option) for option in options]
        if not self.interactive:
            print(title)
            if detail:
                print(detail)
            for index, label in enumerate(labels, 1):
                print(f"{index}. {label}")
            while True:
                try:
                    index = int(input(prompt))
                except ValueError:
                    index = 0
                if 1 <= index <= len(options):
                    return options[index - 1]
                print("Invalid selection. Enter a number from the list.")

        digits = ""
        error = ""
        start = 0
        footer = f"Up/Down and Enter or type a number, Esc for {labels[-1]}"
        with _key_reader() as read_key:
            while True:
                rows = max(1, self.console.height - 5 - bool(detail))
                start = max(start, selected - rows + 1)
                start = min(start, selected, max(0, len(labels) - rows))
                with self.console:
                    self.clear()
                    self._line(title, style="bold cyan")
                    if detail:
                        self._line(detail)
                    for index in range(start, min(start + rows, len(labels))):
                        marker = ">" if index == selected else " "
                        style = "bold reverse" if index == selected else ""
                        self._line(f"{marker} {index + 1:>2}. {labels[index]}", style=style)
                    if len(labels) > rows:
                        self._line(f"{selected + 1} of {len(labels)}", style="dim")
                    self._line(footer, style="dim")
                    if digits or error:
                        self._line(error or f"{prompt}{digits}")

                pressed = read_key(timeout=NUMBER_TIMEOUT if digits else None)
                error = ""
                if pressed == "KEY_ESCAPE":
                    return options[-1]
                if pressed in (None, "KEY_ENTER", "\r", "\n"):
                    return options[int(digits) - 1 if digits else selected]
                elif pressed in ("KEY_UP", "KEY_DOWN"):
                    step = -1 if pressed == "KEY_UP" else 1
                    selected = (selected + step) % len(options)
                    digits = ""
                elif pressed in ("KEY_BACKSPACE", "\x7f", "\b"):
                    digits = digits[:-1]
                elif len(pressed) == 1 and pressed in "0123456789":
                    digits += pressed
                    number = int(digits)
                    if not 1 <= number <= len(options):
                        digits = ""
                        error = "Invalid selection. Enter a number from the list."
                    # Wait only when the number can begin a longer option number.
                    elif number * 10 > len(options):
                        return options[number - 1]

    def _line(self, text, *, style=""):
        self.console.print(text, style=style, markup=False, highlight=False, no_wrap=True, overflow="ellipsis")
