"""Tool state window and update notice: plain language, with technical details on request."""

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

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
from .yt_dlp_source import CHANNELS, Channel, Source

SHADOWED_NOTICE = (
    "This app is using another copy of yt-dlp, not the one winget keeps up to date. "
    "Updating with winget will not change the yt-dlp in use."
)
MANAGED_NOTICE = (
    "This app is using the copy of yt-dlp that it downloaded. Updating with winget only changes "
    "the copy installed by winget, which is not in use."
)
# yt-dlp gives the same warning: there is a stable release at least this often.
MAX_AGE_DAYS = 90
CHANNEL_LABELS: dict[Channel, str] = {"stable": "Stable", "nightly": "Nightly"}
NIGHTLY_WARNING = (
    "Nightly versions get fixes earlier, but they are less tested and may break something that "
    "works today."
)
ORIGIN_LABELS: dict[Origin, str] = {
    "winget": "winget",
    "managed": "Downloaded by this app",
    "other": "Other copy, not installed by winget",
}


def shadow_notice(status: ToolStatus) -> str:
    """Explain why winget updates do not change the yt-dlp in use."""
    return MANAGED_NOTICE if status.origin == "managed" else SHADOWED_NOTICE


def in_use_text(status: ToolStatus) -> str:
    """Name the yt-dlp in use by version and origin."""
    origin = {
        "winget": "installed by winget",
        "managed": "downloaded by this app",
        "other": "another copy installed on this computer",
    }[status.origin]
    return f"yt-dlp {status.version}, {origin}"


def age_notice(status: ToolStatus, today: date) -> str:
    """Warn about an old managed copy; nobody else tells the user about new versions."""
    if status.origin != "managed" or not status.usable:
        return ""
    try:
        released = date(*(int(part) for part in status.version.split(".")[:3]))
    except (TypeError, ValueError):
        return ""
    if (today - released).days <= MAX_AGE_DAYS:
        return ""
    return (
        f"The yt-dlp downloaded by this app is more than {MAX_AGE_DAYS} days old and may stop "
        'working. Use "Try latest" to renew it.'
    )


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
    for status in statuses:
        if status.damaged:
            notices.append(
                f"{status.error}. Downloads are blocked until you choose which yt-dlp to use."
            )
    unusable = [s.spec.name for s in statuses if not s.usable and not s.damaged]
    if unusable:
        notices.append(
            f"Missing or not working: {', '.join(unusable)}. Downloads are blocked until "
            "this is fixed."
        )
    for status in statuses:
        if status.shadows_winget and status.usable:
            notices.append(shadow_notice(status))
        if warning := age_notice(status, date.today()):
            notices.append(warning)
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


@dataclass(frozen=True)
class ToolsContent:
    """What the tool window shows."""

    statuses: list[ToolStatus]
    state: UpdateState
    # True while a download or a maintenance operation is running.
    busy: bool = False
    # Outcome of the last operation.
    result: str = ""


@dataclass(frozen=True)
class ToolsActions:
    """What the tool window can ask the application to do."""

    try_latest: Callable[[Channel], None]
    go_back: Callable[[], None]
    repair: Callable[[], None]


class ToolsWindow(ctk.CTkToplevel):
    """Show the tool notices; versions, origins and paths stay in a collapsed section."""

    def __init__(self, master: ctk.CTk, content: ToolsContent, actions: ToolsActions) -> None:
        super().__init__(master)
        self.title(f"Tools - {APP_NAME}")
        if os.name == "nt":
            self.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))
        self.geometry("560x480")
        self.minsize(480, 360)
        self.transient(master)
        ctk.CTkLabel(self, text="Tools", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        self.notices = ctk.CTkLabel(self, text="", wraplength=510, justify="left", anchor="w")
        self.notices.pack(fill="x", padx=16, pady=(0, 10))
        self.result = ctk.CTkLabel(self, text="", wraplength=510, justify="left", anchor="w")
        self.result.pack(fill="x", padx=16, pady=(0, 10))
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=16, pady=(0, 10))
        # Every window starts with stable, so that nightly is always an explicit choice.
        self.channel: Channel = "stable"
        self.latest_button = ctk.CTkButton(
            buttons, text="Try latest", width=110, command=lambda: actions.try_latest(self.channel)
        )
        self.latest_button.pack(side="left", padx=(0, 8))
        self.back_button = ctk.CTkButton(
            buttons, text="Go back", width=110, command=actions.go_back
        )
        self.back_button.pack(side="left", padx=(0, 8))
        self.repair_button = ctk.CTkButton(
            buttons, text="Choose yt-dlp...", width=130, command=actions.repair
        )
        self.advanced_button = ctk.CTkButton(
            self, text="Show advanced", width=130, fg_color="#555", command=self.toggle_advanced
        )
        self.advanced_button.pack(anchor="w", padx=16)
        ctk.CTkButton(self, text="Close", command=self.destroy).pack(side="bottom", pady=12)
        self.advanced = ctk.CTkFrame(self, fg_color="transparent")
        row = ctk.CTkFrame(self.advanced, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text='Version for "Try latest"').pack(side="left", padx=(0, 8))
        self.channel_menu = ctk.CTkOptionMenu(
            row, values=[CHANNEL_LABELS[c] for c in CHANNELS], command=self._channel_changed
        )
        self.channel_menu.pack(side="left")
        self.channel_warning = ctk.CTkLabel(
            self.advanced, text="", wraplength=510, justify="left", anchor="w"
        )
        self.channel_warning.pack(fill="x")
        # A text box instead of labels, so paths can be selected and copied.
        self.details = ctk.CTkTextbox(self.advanced, wrap="word")
        self.details.pack(fill="both", expand=True)
        self.refresh(content)

    def _channel_changed(self, label: str) -> None:
        self.channel = next(c for c in CHANNELS if CHANNEL_LABELS[c] == label)
        self.channel_warning.configure(
            text=NIGHTLY_WARNING if self.channel == "nightly" else "",
        )

    def refresh(self, content: ToolsContent) -> None:
        """Replace the content after a tool check, or when an operation starts or ends."""
        statuses, state = content.statuses, content.state
        self.notices.configure(text="\n\n".join(tool_notices(statuses, state)))
        yt_dlp = next((s for s in statuses if s.spec.name == YT_DLP.name and s.usable), None)
        lines = [content.result, f"In use: {in_use_text(yt_dlp)}." if yt_dlp else ""]
        self.result.configure(text="\n".join(line for line in lines if line))
        ready = bool(statuses) and not content.busy
        self.latest_button.configure(state="normal" if ready else "disabled")
        self.back_button.configure(state="normal" if ready and state.previous else "disabled")
        self.repair_button.configure(state="normal" if ready else "disabled")
        if any(s.damaged for s in statuses):
            self.repair_button.pack(side="left")
        else:
            self.repair_button.pack_forget()
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", advanced_details(statuses, state))
        self.details.configure(state="disabled")

    def toggle_advanced(self) -> None:
        """Show or hide the technical details."""
        if self.advanced.winfo_manager():
            self.advanced.pack_forget()
            self.advanced_button.configure(text="Show advanced")
        else:
            self.advanced.pack(fill="both", expand=True, padx=16, pady=(10, 0))
            self.advanced_button.configure(text="Hide advanced")


class _ModalWindow(ctk.CTkToplevel):
    """A window that takes the input as soon as it is on screen; Escape closes it."""

    def __init__(self, master: ctk.CTk, title: str, width: int, height: int) -> None:
        super().__init__(master)
        self.title(f"{title} - {APP_NAME}")
        if os.name == "nt":
            self.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))
        self.geometry(f"{width}x{height}")
        self.minsize(width - 60, height - 60)
        self.transient(master)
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


class UpdateNotice(_ModalWindow):
    """Modal notice. Choosing "Update now" confirms exactly the updates it lists."""

    def __init__(
        self,
        master: ctk.CTk,
        updates: list[ToolUpdate],
        errors: tuple[UpdateError, ...],
        on_update: Callable[[], None],
    ) -> None:
        super().__init__(master, "Tool updates", 520, 360)
        self.on_update = on_update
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

    def accept(self) -> None:
        """Close the notice before starting, so progress is visible in the main window."""
        self.destroy()
        self.on_update()


@dataclass(frozen=True)
class RepairOption:
    """One alternative to a damaged copy."""

    label: str
    run: Callable[[], None]
    preselected: bool = False


@dataclass(frozen=True)
class RepairActions:
    """What the damaged copy dialog can ask the application to do."""

    use_winget: Callable[[], None]
    reinstall: Callable[[Source], None]
    go_back: Callable[[], None]


def repair_options(
    status: ToolStatus, state: UpdateState, actions: RepairActions
) -> list[RepairOption]:
    """List the alternatives that work. Only the winget copy is ever preselected."""
    options = []
    winget, previous = state.recovery.winget, state.recovery.previous
    if winget is not None:
        options.append(
            RepairOption(
                f"Use the winget copy (version {winget.version})",
                actions.use_winget,
                preselected=True,
            )
        )
    source = status.source
    options.append(
        RepairOption(
            f"Download version {source.version} again from GitHub"
            if source.version
            else "Download the latest version from GitHub",
            lambda: actions.reinstall(source),
        )
    )
    if previous is not None:
        options.append(RepairOption(f"Go back to {in_use_text(previous)}", actions.go_back))
    return options


class DamagedCopyDialog(_ModalWindow):
    """Let the user choose what replaces a damaged copy; closing it changes nothing."""

    def __init__(self, master: ctk.CTk, error: str, options: list[RepairOption]) -> None:
        super().__init__(master, "yt-dlp cannot be used", 520, 330)
        ctk.CTkLabel(
            self, text="yt-dlp cannot be used", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w", padx=16, pady=(14, 6))
        ctk.CTkLabel(
            self,
            text=f"{error}.\n\nDownloads are blocked until you choose which yt-dlp to use. "
            "If you close this window, nothing changes and you can choose later in Tools.",
            wraplength=480,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 12))
        self.buttons = []
        for option in options:
            button = ctk.CTkButton(self, text=option.label, command=lambda o=option: self._run(o))
            if option.preselected:
                self.bind("<Return>", lambda _event, o=option: self._run(o))
            else:
                button.configure(fg_color="#555")
            button.pack(fill="x", padx=16, pady=(0, 8))
            self.buttons.append(button)
        ctk.CTkButton(self, text="Close", fg_color="#555", width=110, command=self.destroy).pack(
            side="bottom", anchor="e", padx=16, pady=12
        )

    def _run(self, option: RepairOption) -> None:
        """Close before starting, so progress is visible in the main window."""
        self.destroy()
        option.run()
