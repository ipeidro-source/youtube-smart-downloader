"""Native dialogs that report whether one is open, so nothing else appears on top."""

from collections.abc import Callable
from functools import wraps
from tkinter import filedialog as tk_filedialog
from tkinter import messagebox as tk_messagebox
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

_open_dialogs = 0


def dialog_open() -> bool:
    """Tell whether a native dialog is waiting for the user.

    The Tk event loop keeps running behind these dialogs, so timers must ask.
    """
    return _open_dialogs > 0


def _tracked(function: Callable[P, R]) -> Callable[P, R]:
    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> R:
        global _open_dialogs
        _open_dialogs += 1
        try:
            return function(*args, **kwargs)
        finally:
            _open_dialogs -= 1

    return call


class messagebox:
    """The message boxes used by the application."""

    showinfo = staticmethod(_tracked(tk_messagebox.showinfo))
    showwarning = staticmethod(_tracked(tk_messagebox.showwarning))
    showerror = staticmethod(_tracked(tk_messagebox.showerror))
    askyesno = staticmethod(_tracked(tk_messagebox.askyesno))
    askyesnocancel = staticmethod(_tracked(tk_messagebox.askyesnocancel))
    askretrycancel = staticmethod(_tracked(tk_messagebox.askretrycancel))


class filedialog:
    """The file dialogs used by the application."""

    askopenfilename = staticmethod(_tracked(tk_filedialog.askopenfilename))
    askdirectory = staticmethod(_tracked(tk_filedialog.askdirectory))
