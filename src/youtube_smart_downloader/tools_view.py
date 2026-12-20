"""Tool state window: plain-language notices, with technical details on request."""

from pathlib import Path
import os

import customtkinter as ctk

from . import APP_NAME
from .tools import YT_DLP, Origin, ToolStatus

SHADOWED_NOTICE = (
    "This app is using another copy of yt-dlp, not the one winget keeps up to date. "
    "Updating with winget will not change the yt-dlp in use."
)
ORIGIN_LABELS: dict[Origin, str] = {
    "winget": "winget",
    "other": "Other copy, not installed by winget",
}


def tool_notices(statuses: list[ToolStatus]) -> list[str]:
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
    updates = [s.spec.name for s in statuses if s.update == "available"]
    if updates:
        notices.append(
            f'Updates available: {", ".join(updates)}. Use "Update tools" in the main window.'
        )
    return notices or ["Nothing needs your attention."]


def advanced_details(statuses: list[ToolStatus]) -> str:
    """Describe the yt-dlp in use and its other copies, with versions and paths."""
    status = next((s for s in statuses if s.spec.name == YT_DLP.name), None)
    if status is None or not status.path:
        return "No yt-dlp in use."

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
    return "\n\n".join(sections)


class ToolsWindow(ctk.CTkToplevel):
    """Show the tool notices; versions, origins and paths stay in a collapsed section."""

    def __init__(self, master: ctk.CTk, statuses: list[ToolStatus]) -> None:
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
        self.refresh(statuses)

    def refresh(self, statuses: list[ToolStatus]) -> None:
        """Replace the content after a new tool check."""
        self.notices.configure(text="\n\n".join(tool_notices(statuses)))
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", advanced_details(statuses))
        self.details.configure(state="disabled")

    def toggle_advanced(self) -> None:
        """Show or hide the technical details."""
        if self.details.winfo_manager():
            self.details.pack_forget()
            self.advanced_button.configure(text="Show advanced")
        else:
            self.details.pack(fill="both", expand=True, padx=16, pady=(10, 0))
            self.advanced_button.configure(text="Hide advanced")
