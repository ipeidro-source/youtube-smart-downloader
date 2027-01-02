"""What the windows need from the desktop of each system: icon, font, wheel and quit."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk

from . import platforms

LIST_FONT_SIZE = 15
"""Size of the text of the lists, in the units of CustomTkinter."""

LINES_PER_STEP = 3
"""Lines that a list moves with each step of the wheel."""

WHEEL_STEP = 120
"""Movement that Tk reports for one step of the wheel."""


def set_icon(window: Any) -> None:
    """Give a window the icon of the application.

    Only Windows needs it for each one: the others inherit the image of the main window.
    """
    if platforms.on_windows():
        window.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))


def list_font(widget: Any) -> Any:
    """Return the font of the theme for a Tk list, with the scale of a CustomTkinter widget."""
    return widget._apply_font_scaling(ctk.CTkFont(size=LIST_FONT_SIZE))


def wheel_lines(event: Any) -> int:
    """Return how many lines a wheel event moves a list: negative is up.

    Before Tk 9, Linux reports the wheel as buttons 4 and 5, and macOS as lines.
    """
    if event.num in (4, 5):
        return -LINES_PER_STEP if event.num == 4 else LINES_PER_STEP
    delta = int(event.delta)
    if platforms.system() == "macos" and abs(delta) < WHEEL_STEP:
        return -delta
    # A touchpad can send less than one step.
    lines = max(1, abs(delta) // WHEEL_STEP) * LINES_PER_STEP
    return 0 if not delta else -lines if delta > 0 else lines


def set_close_action(window: Any, action: Callable[[], None]) -> None:
    """Run the action when the main window is closed and with the Quit command of macOS."""
    window.protocol("WM_DELETE_WINDOW", action)
    if platforms.system() == "macos":
        # Otherwise, Quit and Command+Q end the process without asking.
        window.createcommand("::tk::mac::Quit", action)
