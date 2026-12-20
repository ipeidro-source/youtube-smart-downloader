"""Tool state window and update notice: plain language, with technical details on request."""

from pathlib import Path
from typing import Callable
import os

import customtkinter as ctk

from . import APP_NAME
from .tool_updates import (
    ToolUpdate,
    UpdateError,
    UpdateState,
    available_updates,
    pending_updates,
    tool_label,
)
from .tools import YT_DLP, Origin, ToolStatus

SHADOWED_NOTICE = (
    "This app is using another copy of yt-dlp, not the one winget keeps up to date. "
    "Updating with winget will not change the yt-dlp in use."
)
ORIGIN_LABELS: dict[Origin, str] = {
    "winget": "winget",
    "other": "Other copy, not installed by winget",
}


def error_text(error: UpdateError) -> str:
    """Describe the last failed update of a package."""
    return f"Last update error ({error.date}), {tool_label(error.package)}: {error.message}"


def update_text(update: ToolUpdate) -> str:
    """Describe an update with its versions and whether it changes the tool in use."""
    text = f"{tool_label(update.package)}: {update.installed or 'unknown'} → {update.available}"
    if not update.in_use:
        text += (
            "\nThis updates the copy installed by winget. It will not change the one this app "
            "is using, which is another copy."
        )
    return text


def tool_notices(statuses: list[ToolStatus], state: UpdateState) -> list[str]:
    """Describe what needs attention without paths or versions."""
    if not statuses:
        return ["The tools have not been checked yet."]
    notices = []
    unusable = [s.spec.name for s in statuses if not s.usable]
    if unusable:
        notices.append(
            f"Missing or not working: {', '.join(unusable)}. Downloads are blocked until "
            "this is fixed."
        )
    if any(s.shadows_winget for s in statuses):
        notices.append(SHADOWED_NOTICE)
    updates = pending_updates(statuses, state.pins)
    if updates:
        names = ", ".join(tool_label(u.package) for u in updates)
        notices.append(f'Updates available: {names}. Use "Update tools" in the main window.')
    if state.pins is not None and state.pins.error and available_updates(statuses):
        notices.append(
            "There are updates, but the app could not check which tools you have pinned in "
            f"winget ({state.pins.error}). Nothing will be updated. Restart the app to try again."
        )
    notices += [error_text(error) for error in state.errors]
    return notices or ["Nothing needs your attention."]


def pin_details(state: UpdateState) -> str:
    """Describe the pins that winget reports for the tools of this app."""
    if state.pins is None:
        text = "Not checked yet"
    elif state.pins.error:
        text = f"Unknown: {state.pins.error}"
    else:
        text = ", ".join(sorted(state.pins.packages)) or "None"
    return f"Pinned in winget, not updated by this app\n  {text}"


def advanced_details(statuses: list[ToolStatus], state: UpdateState) -> str:
    """Describe the yt-dlp in use, its other copies and the winget pins."""
    status = next((s for s in statuses if s.spec.name == YT_DLP.name), None)
    if status is None or not status.path:
        return f"No yt-dlp in use.\n\n{pin_details(state)}"

    def describe(title: str, version: str, origin: Origin, path: str) -> str:
        return (
            f"{title}\n  Version: {version or 'unknown'}\n"
            f"  Origin: {ORIGIN_LABELS[origin]}\n  Path: {path}"
        )

    sections = [describe("yt-dlp in use", status.version, status.origin, status.path)]
    sections += [
        describe("Another copy, not in use", copy.version, copy.origin, copy.path)
        for copy in status.other_copies
    ]
    return "\n\n".join([*sections, pin_details(state)])


class ToolsWindow(ctk.CTkToplevel):
    """Show the tool notices; versions, origins and paths stay in a collapsed section."""

    def __init__(self, master: ctk.CTk, statuses: list[ToolStatus], state: UpdateState) -> None:
        super().__init__(master)
        self.title(f"Tools - {APP_NAME}")
        if os.name == "nt":
            self.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))
        self.geometry("560x420")
        self.minsize(480, 320)
        self.transient(master)
        ctk.CTkLabel(self, text="Tools", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        self.notices = ctk.CTkLabel(self, text="", wraplength=510, justify="left", anchor="w")
        self.notices.pack(fill="x", padx=16, pady=(0, 10))
        self.advanced_button = ctk.CTkButton(
            self, text="Show advanced", width=130, fg_color="#555", command=self.toggle_advanced
        )
        self.advanced_button.pack(anchor="w", padx=16)
        ctk.CTkButton(self, text="Close", command=self.destroy).pack(side="bottom", pady=12)
        # A text box instead of labels, so paths can be selected and copied.
        self.details = ctk.CTkTextbox(self, wrap="word")
        self.refresh(statuses, state)

    def refresh(self, statuses: list[ToolStatus], state: UpdateState) -> None:
        """Replace the content after a new tool check."""
        self.notices.configure(text="\n\n".join(tool_notices(statuses, state)))
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", advanced_details(statuses, state))
        self.details.configure(state="disabled")

    def toggle_advanced(self) -> None:
        """Show or hide the technical details."""
        if self.details.winfo_manager():
            self.details.pack_forget()
            self.advanced_button.configure(text="Show advanced")
        else:
            self.details.pack(fill="both", expand=True, padx=16, pady=(10, 0))
            self.advanced_button.configure(text="Hide advanced")


class UpdateNotice(ctk.CTkToplevel):
    """Modal notice. Choosing "Update now" confirms exactly the updates it lists."""

    def __init__(
        self,
        master: ctk.CTk,
        updates: list[ToolUpdate],
        errors: tuple[UpdateError, ...],
        on_update: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self.on_update = on_update
        self.title(f"Tool updates - {APP_NAME}")
        if os.name == "nt":
            self.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))
        self.geometry("520x360")
        self.minsize(460, 300)
        self.transient(master)
        ctk.CTkLabel(
            self, text="Tool updates available", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w", padx=16, pady=(14, 6))
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=16, pady=12)
        self.update_button = ctk.CTkButton(buttons, text="Update now", command=self.accept)
        self.update_button.pack(side="right")
        self.later_button = ctk.CTkButton(
            buttons, text="Later", fg_color="#555", command=self.destroy
        )
        self.later_button.pack(side="right", padx=(0, 8))
        self.details = ctk.CTkTextbox(self, wrap="word")
        self.details.pack(fill="both", expand=True, padx=16)
        sections = [update_text(update) for update in updates]
        sections += [error_text(error) for error in errors]
        sections.append("Only the tools listed here will be updated, using winget.")
        self.details.insert("1.0", "\n\n".join(sections))
        self.details.configure(state="disabled")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self._modal_timer = self.after(50, self._make_modal)

    def _make_modal(self) -> None:
        # Tk rejects a grab until the window is on screen.
        if self.winfo_viewable():
            self.grab_set()
            self.focus_set()
        else:
            self._modal_timer = self.after(50, self._make_modal)

    def destroy(self) -> None:
        """Stop waiting for the window to appear before removing it."""
        self.after_cancel(self._modal_timer)
        super().destroy()

    def accept(self) -> None:
        """Close the notice before starting, so progress is visible in the main window."""
        self.destroy()
        self.on_update()
