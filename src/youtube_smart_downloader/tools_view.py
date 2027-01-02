"""Tool state window and update notice: plain language, with technical details on request."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from functools import partial

import customtkinter as ctk

from . import APP_NAME, platforms
from .desktop import set_icon
from .tool_source import (
    CHANNELS,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Channel,
    Distribution,
    Source,
)
from .tool_updates import (
    PinState,
    ToolUpdate,
    UpdateError,
    UpdateState,
    available_updates,
    pending_updates,
    shown_version,
    tool_label,
)
from .tools import SPECS, YT_DLP, Origin, ToolStatus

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
# Interval to check if a modal window is already on screen.
MODAL_POLL_MILLISECONDS = 50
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
DISTRIBUTIONS = tuple(dict.fromkeys(spec.distribution for spec in SPECS))


def main_statuses(statuses: list[ToolStatus]) -> list[ToolStatus]:
    """Keep the main program of each distribution, so ffprobe is not repeated with ffmpeg."""
    first: dict[Distribution, ToolStatus] = {}
    for status in statuses:
        first.setdefault(status.spec.distribution, status)
    return list(first.values())


def join_labels(distributions: list[Distribution]) -> str:
    """Name several distributions in a sentence."""
    labels = [distribution.label for distribution in distributions]
    return " and ".join([", ".join(labels[:-1]), labels[-1]] if len(labels) > 1 else labels)


def broken_distributions(statuses: list[ToolStatus]) -> list[Distribution]:
    """List what has to be downloaded because it is missing or does not work.

    Damaged managed copies are left out: the user chooses what replaces them.
    """
    return list(
        dict.fromkeys(s.spec.distribution for s in statuses if not s.usable and not s.damaged)
    )


def external_distributions(statuses: list[ToolStatus]) -> list[Distribution]:
    """List the working tools that the application did not download, so it cannot update."""
    return [
        s.spec.distribution for s in main_statuses(statuses) if s.usable and s.origin != "managed"
    ]


def no_download_text(names: list[str]) -> str:
    """Explain what to do on a computer for which the tools cannot be downloaded."""
    return (
        f"This app cannot download {', '.join(names)} for this computer. Install what is missing "
        "yourself, so that it is in PATH, and restart the app."
    )


def shadow_notice(status: ToolStatus) -> str:
    """Explain why winget updates do not change the yt-dlp in use."""
    return MANAGED_NOTICE if status.origin == "managed" else SHADOWED_NOTICE


def in_use_text(status: ToolStatus) -> str:
    """Name the copy in use by version and origin."""
    origin = {
        "winget": "installed by winget",
        "managed": "downloaded by this app",
        "other": "another copy installed on this computer",
    }[status.origin]
    return f"{status.spec.distribution.label} {shown_version(status)}, {origin}"


def age_notice(status: ToolStatus, today: date) -> str:
    """Warn about an old managed yt-dlp, even if GitHub cannot be asked for a newer one."""
    if status.spec is not YT_DLP or status.origin != "managed" or not status.usable:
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
    damaged = [status for status in statuses if status.damaged]
    for status in main_statuses(damaged):
        notices.append(
            f"{status.error}. Downloads are blocked until you choose which "
            f"{status.spec.distribution.label} to use."
        )
    unusable = [s.spec.name for s in statuses if not s.usable and not s.damaged]
    if unusable:
        notices.append(
            f"Missing or not working: {', '.join(unusable)}. Downloads are blocked until "
            "this is fixed."
        )
        if not platforms.can_download_tools():
            notices.append(no_download_text(unusable))
    if state.pins is None and (external := external_distributions(statuses)):
        notices.append(
            f"This app uses copies of {join_labels(external)} that it did not download, so it "
            "does not update them."
        )
    for status in statuses:
        # Without winget maintenance, nothing in this app would update the winget copy.
        if state.pins is not None and status.spec is YT_DLP and status.shadows_winget:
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


def pin_details(pins: PinState) -> str:
    """Describe the pins that winget reports for the tools of this app."""
    text = f"Unknown: {pins.error}" if pins.error else ", ".join(sorted(pins.packages)) or "None"
    return f"Pinned in winget, not updated by this app\n  {text}"


def advanced_details(statuses: list[ToolStatus], state: UpdateState) -> str:
    """Describe every tool in use and its other copies."""

    def describe(title: str, version: str, origin: Origin, path: str) -> str:
        label = ORIGIN_LABELS[origin]
        if origin == "other" and not platforms.on_windows():
            label = "Other copy, not downloaded by this app"
        return f"{title}\n  Version: {version or 'unknown'}\n  Origin: {label}\n  Path: {path}"

    sections = []
    for status in statuses:
        name = status.spec.name
        if status.path:
            sections.append(
                describe(f"{name} in use", status.version, status.origin, status.path)
                + f"\n  Updates: {status.update_message}"
            )
        else:
            sections.append(f"No {name} in use.")
        sections += [
            describe(f"Another copy of {name}, not in use", copy.version, copy.origin, copy.path)
            for copy in status.other_copies
        ]
    if state.pins is not None:
        sections.append(pin_details(state.pins))
    return "\n\n".join(sections) or "The tools have not been checked yet."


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

    try_latest: Callable[[Distribution, Channel], None]
    go_back: Callable[[Distribution], None]
    repair: Callable[[], None]
    # Download these tools, because they are missing or to replace the copies in use.
    install: Callable[[list[Distribution]], None]


@dataclass(frozen=True)
class ToolRow:
    """The controls of one tool in the tool window."""

    label: ctk.CTkLabel
    latest: ctk.CTkButton
    back: ctk.CTkButton


class ToolsWindow(ctk.CTkToplevel):
    """Show the tool notices; versions, origins and paths stay in a collapsed section."""

    def __init__(self, master: ctk.CTk, content: ToolsContent, actions: ToolsActions) -> None:
        super().__init__(master)
        self.title(f"Tools - {APP_NAME}")
        set_icon(self)
        self.geometry("600x560")
        self.minsize(560, 420)
        self.transient(master)
        ctk.CTkLabel(self, text="Tools", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        self.notices = ctk.CTkLabel(self, text="", wraplength=550, justify="left", anchor="w")
        self.notices.pack(fill="x", padx=16, pady=(0, 10))
        self.result = ctk.CTkLabel(self, text="", wraplength=550, justify="left", anchor="w")
        self.result.pack(fill="x", padx=16, pady=(0, 10))
        # Every window starts with stable, so that nightly is always an explicit choice.
        self.channel: Channel = "stable"
        table = ctk.CTkFrame(self, fg_color="transparent")
        table.pack(fill="x", padx=16, pady=(0, 10))
        table.grid_columnconfigure(0, weight=1)
        self.rows: dict[Distribution, ToolRow] = {}
        for index, distribution in enumerate(DISTRIBUTIONS):
            row = ToolRow(
                ctk.CTkLabel(table, text="", justify="left", anchor="w", wraplength=330),
                ctk.CTkButton(
                    table,
                    text="Try latest",
                    width=100,
                    command=lambda d=distribution: actions.try_latest(d, self._channel_of(d)),
                ),
                ctk.CTkButton(
                    table,
                    text="Go back",
                    width=100,
                    command=lambda d=distribution: actions.go_back(d),
                ),
            )
            row.label.grid(row=index, column=0, sticky="ew", pady=3)
            row.latest.grid(row=index, column=1, padx=8, pady=3)
            row.back.grid(row=index, column=2, pady=3)
            self.rows[distribution] = row
        # Only the actions that the current tools need are shown.
        self.action_row = ctk.CTkFrame(self, fg_color="transparent")
        self.repair_button = ctk.CTkButton(
            self.action_row, text="Choose a replacement...", command=actions.repair
        )
        self.install_button = ctk.CTkButton(
            self.action_row,
            text="Download missing tools...",
            command=lambda: actions.install(broken_distributions(self.statuses)),
        )
        self.switch_button = ctk.CTkButton(
            self.action_row,
            text="Let this app manage them...",
            command=lambda: actions.install(external_distributions(self.statuses)),
        )
        self.advanced_button = ctk.CTkButton(
            self, text="Show advanced", width=130, fg_color="#555", command=self.toggle_advanced
        )
        self.advanced_button.pack(anchor="w", padx=16)
        ctk.CTkButton(self, text="Close", command=self.destroy).pack(side="bottom", pady=12)
        self.advanced = ctk.CTkFrame(self, fg_color="transparent")
        channels = ctk.CTkFrame(self.advanced, fg_color="transparent")
        channels.pack(fill="x")
        ctk.CTkLabel(channels, text='yt-dlp version for "Try latest"').pack(
            side="left", padx=(0, 8)
        )
        self.channel_menu = ctk.CTkOptionMenu(
            channels, values=[CHANNEL_LABELS[c] for c in CHANNELS], command=self._channel_changed
        )
        self.channel_menu.pack(side="left")
        self.channel_warning = ctk.CTkLabel(
            self.advanced, text="", wraplength=550, justify="left", anchor="w"
        )
        self.channel_warning.pack(fill="x")
        # A text box instead of labels, so paths can be selected and copied.
        self.details = ctk.CTkTextbox(self.advanced, wrap="word")
        self.details.pack(fill="both", expand=True)
        self.refresh(content)

    def _channel_of(self, distribution: Distribution) -> Channel:
        return self.channel if distribution is YT_DLP_DISTRIBUTION else "stable"

    def _channel_changed(self, label: str) -> None:
        self.channel = next(c for c in CHANNELS if CHANNEL_LABELS[c] == label)
        self.channel_warning.configure(
            text=NIGHTLY_WARNING if self.channel == "nightly" else "",
        )

    def refresh(self, content: ToolsContent) -> None:
        """Replace the content after a tool check, or when an operation starts or ends."""
        statuses, state = content.statuses, content.state
        self.statuses = statuses
        self.notices.configure(text="\n\n".join(tool_notices(statuses, state)))
        self.result.configure(text=content.result)
        ready = bool(statuses) and not content.busy
        can_download = platforms.can_download_tools()
        for status in main_statuses(statuses):
            distribution = status.spec.distribution
            row = self.rows[distribution]
            row.label.configure(
                text=in_use_text(status)
                if status.usable
                else f"{distribution.label}: not available"
            )
            row.latest.configure(state="normal" if ready and can_download else "disabled")
            can_go_back = ready and distribution in state.previous
            row.back.configure(state="normal" if can_go_back else "disabled")
        needed = [
            (self.repair_button, any(s.damaged for s in statuses)),
            (self.install_button, can_download and bool(broken_distributions(statuses))),
            (self.switch_button, can_download and bool(external_distributions(statuses))),
        ]
        for button, shown in needed:
            button.configure(state="normal" if ready else "disabled")
            button.pack_forget()
            if shown:
                button.pack(side="left", padx=(0, 8))
        if any(shown for _, shown in needed):
            self.action_row.pack(fill="x", padx=16, pady=(0, 10), before=self.advanced_button)
        else:
            self.action_row.pack_forget()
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


class ModalWindow(ctk.CTkToplevel):
    """A window that takes the input as soon as it is on screen; Escape closes it."""

    def __init__(self, master: ctk.CTk, title: str, width: int, height: int) -> None:
        super().__init__(master)
        self.title(f"{title} - {APP_NAME}")
        set_icon(self)
        self.geometry(f"{width}x{height}")
        self.minsize(width - 60, height - 60)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self._modal_timer = self.after(MODAL_POLL_MILLISECONDS, self._make_modal)

    def _make_modal(self) -> None:
        # Tk rejects a grab until the window is on screen.
        if self.winfo_viewable():
            self.grab_set()
            self.focus_set()
        else:
            self._modal_timer = self.after(MODAL_POLL_MILLISECONDS, self._make_modal)

    def destroy(self) -> None:
        """Stop waiting for the window to appear before removing it."""
        self.after_cancel(self._modal_timer)
        super().destroy()


class UpdateNotice(ModalWindow):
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
        source = "with winget" if any(u.release is None for u in updates) else "from GitHub"
        sections.append(f"Only the tools listed here will be updated, {source}.")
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

    use: Callable[[Distribution, Source], None]
    reinstall: Callable[[Distribution, Source], None]


def damaged_label(status: ToolStatus) -> str:
    """Name what replaces a damaged copy; old FFmpeg builds may no longer be published."""
    distribution = status.spec.distribution
    version = "" if distribution is FFMPEG_DISTRIBUTION else status.source.version
    return f"{distribution.label} {version}".strip()


def repair_options(
    status: ToolStatus, state: UpdateState, actions: RepairActions
) -> list[RepairOption]:
    """List the alternatives that work. Only the winget copy is ever preselected."""
    options = []
    distribution, source = status.spec.distribution, status.source
    winget = state.recovery.winget
    if winget is not None:
        options.append(
            RepairOption(
                f"Use the winget copy (version {shown_version(winget)})",
                lambda: actions.use(distribution, winget.source),
                preselected=True,
            )
        )
    if platforms.can_download_tools():
        options.append(
            RepairOption(
                f"Download {damaged_label(status)} again from GitHub",
                lambda: actions.reinstall(distribution, source),
            )
        )
    options += [
        RepairOption(f"Use {in_use_text(other)}", partial(actions.use, distribution, other.source))
        for other in state.recovery.others
    ]
    return options


class DamagedCopyDialog(ModalWindow):
    """Let the user choose what replaces a damaged copy; closing it changes nothing."""

    def __init__(self, master: ctk.CTk, status: ToolStatus, options: list[RepairOption]) -> None:
        label = status.spec.distribution.label
        title = f"{label} cannot be used"
        super().__init__(master, title, 520, 370)
        ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        advice = (
            f"Downloads are blocked until you choose which {label} to use. "
            "If you close this window, nothing changes and you can choose later in Tools."
        )
        ctk.CTkLabel(
            self,
            text=f"{status.error}.\n\n{advice if options else no_download_text([label])}",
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
