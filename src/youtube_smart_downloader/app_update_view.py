"""Notice of a newer version of the application and progress of its installation."""

from __future__ import annotations

from collections.abc import Callable

import customtkinter as ctk

from . import APP_NAME, __version__
from .about import open_link
from .app_update import release_page
from .tool_releases import Release
from .tools_view import ModalWindow

CHECK_LABEL = "Look for new versions at startup"


class ApplicationNotice(ModalWindow):
    """Announce a newer version. Choosing "Update now" confirms its download and use."""

    def __init__(
        self, master: ctk.CTk, release: Release, size: str, on_update: Callable[[], None] | None
    ) -> None:
        """Create the window.

        Args:
            master: Main window.
            release: The newer version.
            size: Size of its download, for the user.
            on_update: Installs it; None if the user has to do it from the release page.
        """
        super().__init__(master, "New version", 480, 260)
        self.on_update = on_update
        ctk.CTkLabel(
            self, text="A new version is available", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w", padx=16, pady=(14, 6))
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=16, pady=12)
        self.news_button = ctk.CTkButton(
            buttons,
            text="What is new",
            fg_color="#555",
            command=lambda: open_link(self, release_page(release)),
        )
        self.update_button = ctk.CTkButton(
            buttons, text="Update now", width=110, command=self.accept
        )
        if on_update is not None:
            self.news_button.pack(side="left")
            what_happens = (
                f"{APP_NAME} will close and open again in the new version. "
                "Your preferences are kept."
            )
        else:
            # The same page has the news and the download.
            self.update_button.configure(
                text="Open download page", command=self.news_button.cget("command")
            )
            what_happens = (
                f"{APP_NAME} cannot replace itself on this system. Download the new version, "
                "close the application and replace it by hand. Your preferences are kept."
            )
        self.update_button.pack(side="right")
        self.later_button = ctk.CTkButton(
            buttons, text="Later", width=80, fg_color="#555", command=self.destroy
        )
        self.later_button.pack(side="right", padx=(0, 8))
        self.details = ctk.CTkLabel(
            self,
            text=f"Installed version: {__version__}\n"
            f"New version: {release.version}\n"
            f"Download: {size}, from GitHub\n\n"
            f"{what_happens}",
            wraplength=440,
            justify="left",
            anchor="w",
        )
        self.details.pack(fill="x", padx=16)

    def accept(self) -> None:
        """Close the notice before starting, because the progress has its own window."""
        self.destroy()
        if self.on_update is not None:
            self.on_update()


class ApplicationProgress(ModalWindow):
    """Progress of the update. It takes the input, so nothing else can start meanwhile.

    All its controls exist from the beginning: during the replacement, the application cannot
    import modules, so nothing new is created.
    """

    def __init__(self, master: ctk.CTk, version: str, on_cancel: Callable[[], None]) -> None:
        super().__init__(master, "Update", 480, 260)
        self.on_cancel = on_cancel
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _event: self.cancel())
        self.heading = ctk.CTkLabel(
            self, text=f"Updating to version {version}", font=ctk.CTkFont(size=20, weight="bold")
        )
        self.heading.pack(anchor="w", padx=16, pady=(14, 6))
        self.button = ctk.CTkButton(
            self, text="Cancel", width=90, fg_color="gray", command=self.cancel
        )
        self.button.pack(side="bottom", anchor="e", padx=16, pady=12)
        self.bar = ctk.CTkProgressBar(self)
        self.bar.pack(fill="x", padx=16, pady=(4, 10))
        self.bar.set(0)
        self.status = ctk.CTkLabel(self, text="", wraplength=440, justify="left", anchor="w")
        self.status.pack(fill="x", padx=16)

    def cancel(self) -> None:
        """Ask to stop, if it is still possible."""
        if self.button.cget("state") != "disabled":
            self.on_cancel()

    def show_status(self, text: str) -> None:
        """Say what is being done."""
        self.status.configure(text=text)

    def show_download(self, percentage: int) -> None:
        """Move the bar."""
        self.bar.set(percentage / 100)

    def lock(self) -> None:
        """Stop accepting the cancellation, once it is requested or no longer possible."""
        self.button.configure(state="disabled")

    def show_fatal(self, text: str, on_close: Callable[[], None]) -> None:
        """Only let the user read the message and close the application."""
        self.heading.configure(text="Update failed")
        self.show_status(text)
        self.on_cancel = on_close
        self.button.configure(text="Close", state="normal")
