"""Application identity, project links and locally readable release licenses."""

import subprocess
import sys
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk

from . import APP_NAME, AUTHOR, COPYRIGHT, LICENSE_NAME, PROJECT_URL, SUPPORT_URL, __version__
from .desktop import set_icon
from .dialogs import dialog_open
from .tools_view import ModalWindow

XDG_OPEN = "xdg-open"
"""Program that opens an address in the browser chosen in a Linux desktop."""

OPENER_SECONDS = 10.0
"""How long xdg-open can take to fail. Later, it is still running because the browser is open."""

OPENER_POLL_MILLISECONDS = 100
"""Interval to look at whether xdg-open has failed."""

SOURCE_NOTE = (
    "The application is running from its source code, which does not include other components. "
    "The installed Python and each of its packages have their own license."
)
"""Instead of the notices, which each package has for what it includes."""


def license_text() -> str:
    """Return the license and, in a package, the notices of the components that it includes."""
    if getattr(sys, "frozen", False):
        folder = Path(sys._MEIPASS) / "release-docs"  # type: ignore[attr-defined]
        files, note = [folder / "LICENSE.txt", folder / "THIRD_PARTY_NOTICES.txt"], []
    else:
        files, note = [Path(__file__).resolve().parents[2] / "LICENSE"], [SOURCE_NOTE]
    try:
        return "\n\n".join([*(path.read_text(encoding="utf-8") for path in files), *note])
    except OSError as exc:
        return f"License notices could not be read: {exc}\n\nSee {PROJECT_URL}/blob/main/LICENSE"


class AboutWindow(ctk.CTkToplevel):
    """Window with the version, links and licenses of the application."""

    def __init__(self, master: ctk.CTk, on_check: Callable[[], None] | None = None) -> None:
        """Create the window.

        Args:
            master: Main window.
            on_check: Looks for a newer version; None if the application cannot update itself.
        """
        super().__init__(master)
        self.title(f"About {APP_NAME}")
        set_icon(self)
        self.geometry("540x480")
        self.minsize(500, 440)
        self.transient(master)
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True, padx=16, pady=(4, 10))
        overview = tabs.add("About")
        licenses = tabs.add("Licenses")
        ctk.CTkLabel(overview, text=APP_NAME, font=ctk.CTkFont(size=22, weight="bold")).pack(
            pady=(12, 8)
        )
        self.version_label = ctk.CTkLabel(overview, text=f"Version {__version__}")
        self.version_label.pack()
        ctk.CTkLabel(
            overview, text=f"Developed by {AUTHOR}\n{COPYRIGHT}\n{LICENSE_NAME} License"
        ).pack(pady=(4, 10))
        ctk.CTkLabel(
            overview,
            text="Built with Python and CustomTkinter.\n"
            "Downloads use yt-dlp; media processing uses FFmpeg.\n"
            "Only download content you have permission to use.",
            wraplength=460,
        ).pack(pady=(0, 14))
        links = ctk.CTkFrame(overview, fg_color="transparent")
        links.pack(fill="x", padx=8)
        links.grid_columnconfigure((0, 1), weight=1)
        for index, (label, url) in enumerate(
            (
                ("Project", PROJECT_URL),
                ("Support", SUPPORT_URL),
                ("Privacy", PROJECT_URL + "/blob/main/docs/PRIVACY.md"),
            )
        ):
            ctk.CTkButton(links, text=label, command=lambda url=url: open_link(self, url)).grid(
                row=index // 2, column=index % 2, sticky="ew", padx=4, pady=4
            )
        self.check_button = ctk.CTkButton(overview, text="Check for updates")
        self.check_result = ctk.CTkLabel(overview, text="", wraplength=460)
        if on_check is not None:
            self.check_button.configure(command=on_check)
            self.check_button.pack(pady=(14, 4))
            self.check_result.pack()
        self.notices = ctk.CTkTextbox(licenses, wrap="word")
        self.notices.pack(fill="both", expand=True, padx=4, pady=4)
        self.notices.insert("1.0", license_text())
        self.notices.configure(state="disabled")
        ctk.CTkButton(self, text="Close", command=self.destroy).pack(pady=(0, 12))

    def show_check(self, result: str, available: bool) -> None:
        """Say what the check found, and whether another one can start."""
        self.check_result.configure(text=result)
        self.check_button.configure(state="normal" if available else "disabled")


class LinkWindow(ModalWindow):
    """Show an address that the system could not open, so that the user can copy it."""

    def __init__(self, master: Any, url: str) -> None:
        super().__init__(master, "Link", 480, 190)
        self._previous = self.grab_current()
        ctk.CTkLabel(
            self,
            text="The browser could not be opened. Copy this address to open it yourself:",
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=16, pady=(16, 8))
        self.address = ctk.CTkEntry(self)
        self.address.insert(0, url)
        self.address.configure(state="readonly")
        self.address.pack(fill="x", padx=16)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=16, pady=12)
        ctk.CTkButton(buttons, text="Close", width=90, command=self.destroy).pack(side="right")
        self.copy_button = ctk.CTkButton(buttons, text="Copy", width=90, command=self.copy)
        self.copy_button.pack(side="right", padx=(0, 8))

    def copy(self) -> None:
        """Put the address in the clipboard."""
        self.clipboard_clear()
        self.clipboard_append(self.address.get())

    def destroy(self) -> None:
        """Give the input back to the window that had it, if it was also modal."""
        super().destroy()
        if self._previous is not None and self._previous.winfo_exists():
            self._previous.grab_set()


def _start_opener(url: str) -> subprocess.Popen[bytes] | None:
    """Start xdg-open, if it is the browser of this system. Raise webbrowser.Error if none is.

    webbrowser would say that it opened the address, because xdg-open only ends, with an error,
    after looking for a browser.
    """
    if getattr(webbrowser.get(), "name", "") != XDG_OPEN:
        return None
    try:
        return subprocess.Popen(
            [XDG_OPEN, url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,  # The browser must survive the application.
        )
    except OSError as exc:
        raise webbrowser.Error(str(exc)) from exc


def open_link(master: Any, url: str) -> None:
    """Open an address in the browser, or show it if the system cannot."""
    try:
        opener = _start_opener(url)
        opened = opener is not None or webbrowser.open_new_tab(url)
    except webbrowser.Error:
        opener, opened = None, False
    if not opened:
        LinkWindow(master, url)
    if opener is None:
        return
    # The window of the link can be closed meanwhile, but not the main one.
    root = master.winfo_toplevel().nametowidget(".")
    deadline = time.monotonic() + OPENER_SECONDS

    def check() -> None:
        code = opener.poll()
        if code is None and time.monotonic() < deadline or code and dialog_open():
            root.after(OPENER_POLL_MILLISECONDS, check)
        elif code:
            LinkWindow(master if master.winfo_exists() else root, url)

    check()
