"""English-language desktop GUI."""

from __future__ import annotations

import argparse
import queue
import threading
import time
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any, TypeVar

import customtkinter as ctk

from . import APP_NAME, __version__, platforms
from .about import AboutWindow, open_link
from .advanced_view import AdvancedSettings, AdvancedWindow
from .app_update import (
    AFTER_UPDATE_OPTION,
    SMOKE_TEST_OPTION,
    Instances,
    RestoreError,
    StartError,
    UpdateError,
    Updater,
    can_look_for_versions,
    can_replace_itself,
    clean,
    current_executable,
    find_update,
    release_client,
    release_page,
    write_result,
)
from .app_update_view import ApplicationNotice, ApplicationProgress
from .core import (
    ADVANCED_SETTINGS_LABEL,
    AUDIO,
    AUTOMATIC_SUBTITLES_LABEL,
    BEST_AUDIO,
    COMPATIBLE_AUDIO,
    CONTENT_LABELS,
    LANGUAGES,
    SUBTITLES,
    VIDEO,
    Preferences,
)
from .desktop import list_font, set_close_action, set_icon
from .dialogs import dialog_open, filedialog, messagebox
from .engine import Cancelled, DownloadEngine
from .inputs import classify_url, parse_text_links
from .language_picker import LanguagePicker
from .languages import LANGUAGE_NAMES
from .managed_tools import ManagedTool, ToolChanges, install_releases, recovery_options
from .processes import ProcessRunner
from .requests import DownloadRequest, parse_time_range
from .settings import load, save
from .storage import DownloadReport
from .tool_releases import (
    WAITING_PERIOD,
    ManagedError,
    Release,
    ReleaseCatalog,
    ReleaseClient,
    newest,
)
from .tool_source import DENO_DISTRIBUTION, FFMPEG_DISTRIBUTION, Channel, Distribution, Source
from .tool_updates import (
    ToolUpdate,
    UpdateErrors,
    UpdateState,
    available_updates,
    find_releases,
    pending_updates,
)
from .tools import (
    SPECS,
    YT_DLP,
    Recovery,
    ToolManager,
    ToolPaths,
    ToolStatus,
)
from .tools_view import (
    CHANNEL_LABELS,
    NIGHTLY_WARNING,
    DamagedCopyDialog,
    RepairActions,
    ToolsActions,
    ToolsContent,
    ToolsWindow,
    UpdateNotice,
    broken_distributions,
    external_distributions,
    in_use_text,
    join_labels,
    no_download_text,
    repair_options,
    shadow_notice,
)
from .winget import WINGET_MAINTENANCE, WingetMaintenance

# Values of "Quality" in the main window. Only the audio has its own ones.
VIDEO_QUALITY_LABELS = {"best": "Best available", "1080": "1080p", "720": "720p", "480": "480p"}
AUDIO_QUALITY_LABELS = {
    COMPATIBLE_AUDIO: "Most compatible (M4A)",
    BEST_AUDIO: "Best quality",
}

# Interval to check the background work: its events, a previous tool check and its end on closing.
POLL_MILLISECONDS = 100
# Delay of the first tool check after opening the window.
TOOL_CHECK_DELAY_MILLISECONDS = 200
# How long the notices of the tools wait for the check of the application, which goes first.
APPLICATION_CHECK_WAIT_SECONDS = 20.0
# Delay of the startup check of the executable (--smoke-test).
SMOKE_TEST_DELAY_MILLISECONDS = 300

T = TypeVar("T")


def language_options(audio: bool) -> dict[str, str]:
    """Map the labels of the language lists to their codes, sorted by name."""
    names = dict(LANGUAGE_NAMES)
    if audio:
        names.update({"original": LANGUAGES["original"], "auto": LANGUAGES["auto"]})
    return {
        f"{name} [{code}]": code for code, name in sorted(names.items(), key=lambda item: item[1])
    }


def age_text(age: timedelta) -> str:
    """Say how long a release has been public, in whole days or hours."""
    count, unit = (age.days, "day") if age.days else (max(0, age.seconds // 3600), "hour")
    return f"{count} {unit}{'' if count == 1 else 's'}"


def _parts(report: DownloadReport) -> str:
    """Name what an incomplete result lacks."""
    return "audio languages" if report["content"] == AUDIO else "subtitles"


def session_summary(report: DownloadReport) -> str:
    """Count the results of a session and explain the ones that are not complete."""
    content = report["content"]
    skipped = f"{len(report['archived'])} already archived"
    # An existing file of a video is an error.
    if content != VIDEO:
        skipped += f"; {len(report['existing'])} already in the folder"
    lines = [
        f"{'Stopped' if report['not_processed'] else 'Completed'}: "
        f"{len(report['downloaded'])} downloaded; "
        f"{skipped}; "
        f"{len(report['omitted'])} skipped; {len(report['failed'])} errors."
    ]
    if report["incomplete"]:
        lines.append(f"Downloaded without some {_parts(report)}: {len(report['incomplete'])}.")
    if report["not_processed"]:
        lines.append(f"Not processed: {len(report['not_processed'])}.")
    if report["error"]:
        lines.append(report["error"])
    if report["not_processed"]:
        lines.append("Repeat the same list later to continue with the remaining videos.")
    return "\n".join([*lines, f"Report: {report['report_path']}"])


def size_text(release: Release) -> str:
    """Approximate download size."""
    return f"about {max(1, round(release.size / 1_000_000))} MB"


class App(ctk.CTk):
    """Main window. Workers run in threads and report to it through a queue."""

    def __init__(
        self,
        *,
        hidden: bool = False,
        looks_for_versions: bool = False,
        instances: Instances | None = None,
        update_result: Path | None = None,
    ) -> None:
        """Create the window.

        Args:
            hidden: Only to check the startup, without looking for tools or versions.
            looks_for_versions: Whether newer versions of the application are announced.
            instances: The place of this window; None if the application cannot update itself.
            update_result: File where the version that opened this one expects a confirmation.
        """
        super().__init__()
        self.looks_for_versions = looks_for_versions
        self.instances = instances
        self.update_result = update_result
        self.clean_event = threading.Event()
        self.clean_worker: threading.Thread | None = None
        self.release_event = threading.Event()
        self.release_worker: threading.Thread | None = None
        # The newer version to announce as soon as nothing else needs the user.
        self._new_release: Release | None = None
        self._application_notice: ApplicationNotice | None = None
        self._application_progress: ApplicationProgress | None = None
        self._application_wait_until = 0.0
        # The check requested in the About window: whether it is running, and its last result.
        self._checking_release = False
        self._release_result = ""
        self._update_page = ""
        # From the replacement of the executable until the new version opens or it is restored.
        self._replacing = False
        if hidden:
            self.withdraw()
        self.closing = False
        self.tools_ready = False
        self.tool_statuses: list[ToolStatus] = []
        self.update_state = UpdateState()
        self._update_notice: UpdateNotice | None = None
        self._damage_dialog: DamagedCopyDialog | None = None
        self._busy = False
        self._tool_result = ""
        self._notice_pending = False
        self._notice_shown = False
        # The managed tools are offered once per user, and the missing ones once per session.
        self._offer_pending = False
        self._install_offered = False
        self.check_event = threading.Event()
        self.check_worker: threading.Thread | None = None
        self._about_window: AboutWindow | None = None
        self._tools_window: ToolsWindow | None = None
        self._advanced_window: AdvancedWindow | None = None
        self.impersonation_profiles: list[str] = []
        self.title(APP_NAME)
        icon_directory = Path(__file__).with_name("assets")
        self._app_icon = tk.PhotoImage(file=str(icon_directory / "app-icon.png"))
        self.iconphoto(True, self._app_icon)
        set_icon(self)
        self.geometry("840x700")
        self.minsize(780, 660)
        ctk.set_appearance_mode("System")
        data = load()
        self.events: queue.Queue[tuple[Any, ...]] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.engine: DownloadEngine | None = None
        self.url = tk.StringVar(value="")
        self.range_start = tk.StringVar(value="")
        self.range_end = tk.StringVar(value="")
        self.destination = tk.StringVar(value=data["destination"])
        self.imported_links: list[DownloadRequest] = []
        self.imported_name: str | None = None
        # It is not a preference: it could go unnoticed the next time.
        self.content = tk.StringVar(value=VIDEO)
        self.audio_languages = list(data["audio_languages"])
        self.subtitle_languages = list(data["subtitle_languages"])
        self.default_audio = tk.StringVar(value=data["default_audio"])
        self.automatic_subtitles = tk.BooleanVar(value=data["automatic_subtitles"])
        self.output_container = tk.StringVar(value=data["container"])
        self.impersonation = tk.StringVar(value=data["impersonation"])
        self.missing = tk.StringVar(value=str(data.get("missing") or "skip"))
        self.retry_wait_seconds = int(data["retry_wait_seconds"])
        self.video_pause_seconds = int(data["video_pause_seconds"])
        self.quality = tk.StringVar(value=str(data.get("quality") or "best"))
        self.audio_quality = tk.StringVar(value=data["audio_quality"])
        self.video_audio_quality = tk.StringVar(value=data["video_audio_quality"])
        self.subfolder = tk.BooleanVar(value=bool(data.get("playlist_subfolder", True)))
        self.managed_tools_offered = bool(data["managed_tools_offered"])
        self.ignore_narrator_tracks = bool(data["ignore_narrator_tracks"])
        self.check_for_updates = bool(data["check_for_updates"])
        self._build()
        self.url.trace_add("write", self._input_changed)
        self.after(POLL_MILLISECONDS, self._poll)
        set_close_action(self, self._close)
        self.start_button.configure(state="disabled")
        if not hidden:
            self.after(TOOL_CHECK_DELAY_MILLISECONDS, self._begin_tool_check)
            self.after(TOOL_CHECK_DELAY_MILLISECONDS, self._begin_startup_release_check)
            self.after(POLL_MILLISECONDS, self._window_opened)

    def _window_opened(self) -> None:
        """Once the window is on screen, confirm an update and delete the earlier version."""
        if self.closing or self.instances is None:
            return
        if not self.winfo_viewable() and self.state() != "iconic":
            self.after(POLL_MILLISECONDS, self._window_opened)
            return
        if self.update_result is not None:
            try:
                write_result(self.update_result)
            except OSError as exc:
                self._log(f"The update could not be confirmed: {exc.strerror}")
        self.clean_worker = threading.Thread(
            target=clean, args=(current_executable(), self.instances, self.clean_event)
        )
        self.clean_worker.start()

    def _build(self) -> None:
        main = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=14, pady=10)
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(header, text=APP_NAME, font=ctk.CTkFont(size=23, weight="bold")).pack(
            side="left"
        )
        ctk.CTkButton(header, text="About", width=70, command=self._show_about).pack(side="right")
        ctk.CTkButton(header, text="Tools", width=70, command=self._show_tools).pack(
            side="right", padx=(0, 8)
        )
        source_row = ctk.CTkFrame(main, fg_color="transparent")
        source_row.pack(fill="x")
        ctk.CTkEntry(
            source_row, textvariable=self.url, placeholder_text="YouTube video or playlist link"
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.import_button = ctk.CTkButton(
            source_row, text="Import links...", width=120, command=self._import_links
        )
        self.import_button.pack(side="right")
        self.input_label = ctk.CTkLabel(
            main, text="Paste a video or playlist link, or import a TXT file.", height=22
        )
        self.input_label.pack(anchor="w")
        content_row = ctk.CTkFrame(main, fg_color="transparent")
        content_row.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(content_row, text="What to download").pack(side="left", padx=(0, 8))
        self.content_menu = ctk.CTkSegmentedButton(
            content_row, values=list(CONTENT_LABELS.values()), command=self._content_changed
        )
        self.content_menu.pack(side="left")
        self.content_menu.set(CONTENT_LABELS[self.content.get()])
        times = ctk.CTkFrame(main, fg_color="transparent")
        times.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(times, text="Start").pack(side="left")
        self.start_entry = ctk.CTkEntry(times, textvariable=self.range_start, width=85)
        self.start_entry.pack(side="left", padx=(6, 12))
        ctk.CTkLabel(times, text="End").pack(side="left")
        self.end_entry = ctk.CTkEntry(times, textvariable=self.range_end, width=85)
        self.end_entry.pack(side="left", padx=(6, 12))
        ctk.CTkLabel(times, text="Optional: SS / MM:SS / HH:MM:SS").pack(side="left")
        self.start_entry.configure(state="disabled")
        self.end_entry.configure(state="disabled")
        row = ctk.CTkFrame(main, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text="Destination").pack(side="left", padx=(0, 8))
        ctk.CTkEntry(row, textvariable=self.destination).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(row, text="Browse...", width=85, command=self._browse).pack(side="right")
        ctk.CTkCheckBox(
            main, text="Create a subfolder for the source", variable=self.subfolder, height=24
        ).pack(anchor="w", pady=6)
        disabled_text = ctk.ThemeManager.theme["CTkCheckBox"]["text_color_disabled"]
        # Controls, with their labels, and what to download for each group to have an effect.
        self.video_controls: list[Any] = []
        self.audio_controls: list[Any] = []
        self.subtitle_controls: list[Any] = []
        self.quality_controls: list[Any] = []
        self.content_controls = (
            (self.video_controls, {VIDEO}),
            (self.audio_controls, {VIDEO, AUDIO}),
            (self.subtitle_controls, {VIDEO, SUBTITLES}),
            (self.quality_controls, {VIDEO, AUDIO}),
        )
        tracks = ctk.CTkFrame(main, fg_color="transparent")
        tracks.pack(fill="x", pady=(0, 6))
        tracks.grid_columnconfigure((0, 1), weight=1, uniform="tracks")
        for audio, column, title in (
            (True, 0, "Audio languages"),
            (False, 1, "Subtitle languages"),
        ):
            controls = self.audio_controls if audio else self.subtitle_controls
            panel = ctk.CTkFrame(tracks)
            panel.grid(row=0, column=column, sticky="nsew", padx=(0, 5) if audio else (5, 0))
            heading = ctk.CTkLabel(
                panel,
                text=title,
                font=ctk.CTkFont(weight="bold"),
                height=24,
                text_color_disabled=disabled_text,
            )
            heading.pack(anchor="w", padx=8)
            picker = LanguagePicker(
                panel,
                options=language_options(audio),
                command=partial(self._add_track, audio),
            )
            picker.pack(fill="x", padx=8, pady=(0, 5))
            picker.set("Add language...")
            listing = tk.Listbox(
                panel,
                height=4,
                font=list_font(picker),
                exportselection=False,
                activestyle="none",
                borderwidth=0,
                highlightthickness=0,
                background=self._apply_appearance_mode(
                    ctk.ThemeManager.theme["CTkFrame"]["fg_color"]
                ),
                foreground=self._apply_appearance_mode(
                    ctk.ThemeManager.theme["CTkLabel"]["text_color"]
                ),
                disabledforeground=self._apply_appearance_mode(disabled_text),
                selectbackground="#1f6aa5",
                selectforeground="white",
            )
            listing.pack(fill="x", padx=8)
            controls += [heading, picker, listing]
            actions = ctk.CTkFrame(panel, fg_color="transparent")
            actions.pack(fill="x", padx=8, pady=5)
            for label, callback, width in (
                ("Up", lambda is_audio=audio: self._move_selected_track(is_audio, -1), 40),
                ("Down", lambda is_audio=audio: self._move_selected_track(is_audio, 1), 50),
                ("Remove", lambda is_audio=audio: self._remove_selected_track(is_audio), 65),
            ):
                button = ctk.CTkButton(
                    actions, text=label, command=callback, width=width, height=25
                )
                button.pack(side="left", padx=(0, 5))
                controls.append(button)
            if audio:
                self.language_menu = picker
                self.audio_list = listing
                set_default = ctk.CTkButton(
                    actions,
                    text="Set default",
                    width=85,
                    height=25,
                    command=self._make_default_audio,
                )
                set_default.pack(side="right")
                note = ctk.CTkLabel(
                    panel, text="* Playback default", height=24, text_color_disabled=disabled_text
                )
                note.pack(anchor="w", padx=8, pady=(0, 2))
                self.video_controls += [set_default, note]
            else:
                self.subtitle_menu = picker
                self.subtitle_list = listing
                automatic = ctk.CTkCheckBox(
                    panel,
                    text=AUTOMATIC_SUBTITLES_LABEL,
                    variable=self.automatic_subtitles,
                    height=24,
                )
                automatic.pack(anchor="w", padx=8, pady=(0, 2))
                controls.append(automatic)
        self._render_tracks()
        options = ctk.CTkFrame(main, fg_color="transparent")
        options.pack(fill="x", pady=(0, 8))
        options.grid_columnconfigure((0, 1, 2), weight=1, uniform="options")
        for column, (title, controls) in enumerate(
            (("Quality", self.quality_controls), ("Format", self.video_controls))
        ):
            option_label = ctk.CTkLabel(
                options, text=title, height=22, anchor="w", text_color_disabled=disabled_text
            )
            option_label.grid(row=0, column=column, sticky="ew", padx=(0, 8))
            controls.append(option_label)
        self.quality_menu = ctk.CTkOptionMenu(options, command=self._quality_changed)
        self.quality_menu.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self._show_quality()
        self.container_menu = ctk.CTkOptionMenu(
            options, values=["mkv", "mp4"], variable=self.output_container
        )
        self.container_menu.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        self.quality_controls.append(self.quality_menu)
        self.video_controls.append(self.container_menu)
        ctk.CTkButton(
            options, text=f"{ADVANCED_SETTINGS_LABEL}...", command=self._show_advanced
        ).grid(row=1, column=2, sticky="ew")
        actions = ctk.CTkFrame(main, fg_color="transparent")
        actions.pack(fill="x", pady=(0, 8))
        self.start_button = ctk.CTkButton(actions, text="Download", command=self._start)
        self.start_button.pack(side="left", padx=(0, 8))
        self.cancel_button = ctk.CTkButton(
            actions, text="Cancel", state="disabled", fg_color="gray", command=self._cancel
        )
        self.cancel_button.pack(side="left", padx=(0, 8))
        self.install_button = ctk.CTkButton(
            actions, text="Update tools", fg_color="#555", command=self._show_update_notice
        )
        self.bar = ctk.CTkProgressBar(main)
        self.bar.pack(fill="x")
        self.bar.set(0)
        self.status_label = ctk.CTkLabel(
            main, text="Ready", wraplength=740, justify="left", height=24
        )
        self.status_label.pack(anchor="w", pady=(3, 3))
        self.log = ctk.CTkTextbox(main, height=75)
        self.log.pack(fill="both", expand=True)
        self.log.configure(state="disabled")

    def _show_about(self) -> None:
        if self.closing:
            return
        if self._about_window is not None and self._about_window.winfo_exists():
            self._about_window.lift()
            self._about_window.focus_set()
            return
        self._about_window = AboutWindow(
            self, self._begin_manual_release_check if self.looks_for_versions else None
        )
        self._refresh_about()

    def _show_advanced(self) -> None:
        if self.closing:
            return
        if self._advanced_window is not None and self._advanced_window.winfo_exists():
            self._advanced_window.lift()
            self._advanced_window.focus_set()
            return
        self._advanced_window = AdvancedWindow(
            self,
            AdvancedSettings(
                self.missing.get(),
                self.impersonation.get(),
                self.retry_wait_seconds,
                self.video_pause_seconds,
                self.video_audio_quality.get(),
                self.check_for_updates,
                self.ignore_narrator_tracks,
            ),
            self.impersonation_profiles,
            self._save_advanced,
        )

    def _save_advanced(self, settings: AdvancedSettings) -> None:
        """Keep the values for the next download. A running one has its own copy."""
        self.missing.set(settings.missing)
        self.impersonation.set(settings.impersonation)
        self.retry_wait_seconds = settings.retry_wait_seconds
        self.video_pause_seconds = settings.video_pause_seconds
        self.video_audio_quality.set(settings.video_audio_quality)
        self.check_for_updates = settings.check_for_updates
        self.ignore_narrator_tracks = settings.ignore_narrator_tracks
        self._save()

    def _set_impersonation_profiles(self, profiles: list[str]) -> None:
        self.impersonation_profiles = profiles
        if self._advanced_window is not None and self._advanced_window.winfo_exists():
            self._advanced_window.set_profiles(profiles)

    def _show_tools(self) -> None:
        if self.closing:
            return
        if self._tools_window is not None and self._tools_window.winfo_exists():
            self._tools_window.lift()
            self._tools_window.focus_set()
            return
        self._tools_window = ToolsWindow(
            self,
            self._tools_content(),
            ToolsActions(
                self._try_latest, self._go_back, self._show_damage_dialog, self._request_install
            ),
        )

    def _tools_content(self) -> ToolsContent:
        return ToolsContent(self.tool_statuses, self.update_state, self._busy, self._tool_result)

    def _refresh_tools_window(self) -> None:
        if self._tools_window is not None and self._tools_window.winfo_exists():
            self._tools_window.refresh(self._tools_content())

    def _set_tool_statuses(self, statuses: list[ToolStatus], state: UpdateState) -> None:
        self.tool_statuses = statuses
        self.update_state = state
        self._refresh_tools_window()

    def _show_update_notice(self) -> None:
        """Offer the pending updates, at startup or from the "Update tools" button."""
        if self.closing or (self.worker and self.worker.is_alive()):
            return
        if self._update_notice is not None and self._update_notice.winfo_exists():
            return
        updates = pending_updates(self.tool_statuses, self.update_state.pins)
        if not updates:
            return
        self._notice_pending = False
        self._notice_shown = True
        self._update_notice = UpdateNotice(
            self, updates, self.update_state.errors, lambda: self._update_tools(updates)
        )

    def _show_pending_notice(self) -> None:
        """Show the next startup notice or offer once nothing else needs the user or the tools."""
        # The dialog about missing or damaged tools goes first, so their check has to finish.
        application = self._new_release is not None and (
            bool(self.tool_statuses) or not (self.check_worker and self.check_worker.is_alive())
        )
        tools = (
            (self._notice_pending or self._offer_pending)
            and self.tools_ready
            and time.monotonic() >= self._application_wait_until
        )
        if (
            (application or tools)
            and not self.closing
            and not dialog_open()
            # The language lists take the input while they are open.
            and self.grab_current() is None
            and not (self.worker and self.worker.is_alive())
            # A finished job may still have its result waiting to be shown.
            and self.events.empty()
            # A notice that is still opening does not take the input yet.
            and not self._updating_application()
            and not any(
                window is not None and window.winfo_exists()
                for window in (self._update_notice, self._damage_dialog)
            )
        ):
            if application:
                self._show_application_notice()
            elif self._notice_pending:
                self._show_update_notice()
            else:
                self._offer_managed_tools()

    def _offer_managed_tools(self) -> None:
        """Offer once to replace the copies already installed, which this app cannot update."""
        self._offer_pending = False
        external = external_distributions(self.tool_statuses)
        if not external:
            return
        self.managed_tools_offered = True
        self._save()
        names = join_labels(external)
        if messagebox.askyesno(
            "Tool updates",
            f"Let this app download {names} from GitHub and offer their updates?\n\n"
            "It now uses copies installed on this computer, which it does not update.\n\n"
            "You will see the versions and sizes before anything is downloaded. Your copies are "
            'not changed or removed, and "Go back" in Tools returns to them.\n\n'
            "If you choose No, this is not asked again. You can do it later in Tools.",
        ):
            self._request_install(external)

    def _begin_startup_release_check(self) -> None:
        """Look for a newer version of the application, unless the user turned it off."""
        if self.looks_for_versions and self.check_for_updates:
            self._application_wait_until = time.monotonic() + APPLICATION_CHECK_WAIT_SECONDS
            self._begin_release_check(manual=False)

    def _begin_manual_release_check(self) -> None:
        """Answer "Check for updates" with what GitHub says now."""
        if self._busy:
            return
        self._checking_release = True
        self._release_result = "Checking..."
        self._begin_release_check(manual=True)
        self._refresh_about()

    def _begin_release_check(self, *, manual: bool) -> None:
        if self.closing:
            return
        # A new check replaces the startup one, and both write the same cache.
        self.release_event.set()
        earlier = self.release_worker
        event = self.release_event = threading.Event()

        def check() -> None:
            if earlier is not None:
                earlier.join()
            try:
                client = release_client(ProcessRunner(event).check_cancelled)
                self.events.put(("release", find_update(client, refresh=manual), manual))
            except Cancelled:
                pass
            except Exception as exc:
                self.events.put(("release_error", str(exc), manual))

        self.release_worker = threading.Thread(target=check)
        self.release_worker.start()

    def _release_checked(self, release: Release | None, manual: bool) -> None:
        self._application_wait_until = 0.0
        if release is not None:
            if not self._updating_application():
                self._new_release = release
            self._log(f"A new version of the application is available: {release.version}")
        if manual:
            self._checking_release = False
            self._release_result = (
                "The application is up to date."
                if release is None
                else f"Version {release.version} is available."
            )
            self._refresh_about()

    def _release_unknown(self, reason: str, manual: bool) -> None:
        self._application_wait_until = 0.0
        self._log(f"It is unknown whether there is a new version of the application: {reason}")
        if manual:
            self._checking_release = False
            self._release_result = f"Could not check for updates: {reason}"
            self._refresh_about()

    def _refresh_about(self) -> None:
        if self._about_window is not None and self._about_window.winfo_exists():
            available = not self._busy and not self._checking_release
            self._about_window.show_check(self._release_result, available)

    def _updating_application(self) -> bool:
        """Tell whether the notice of a newer version or the progress of its update is open."""
        return any(
            window is not None and window.winfo_exists()
            for window in (self._application_notice, self._application_progress)
        )

    def _show_application_notice(self) -> None:
        release, self._new_release = self._new_release, None
        if release is not None:
            install = partial(self._update_application, release)
            self._application_notice = ApplicationNotice(
                self, release, size_text(release), None if self.instances is None else install
            )

    def _begin_tool_check(self) -> None:
        if self.closing:
            return
        if self.check_worker and self.check_worker.is_alive():
            self.after(POLL_MILLISECONDS, self._begin_tool_check)
            return
        self.check_event = threading.Event()
        manager = ToolManager(self.check_event)
        errors = UpdateErrors()
        self.status_label.configure(text="Checking required tools...")

        def check() -> None:
            try:
                statuses = manager.probe()
                state = UpdateState(
                    errors=errors.load(),
                    previous=tuple(
                        distribution
                        for distribution, store in manager.stores.items()
                        if store.load().previous is not None
                    ),
                )
                if any(status.damaged for status in statuses):
                    # Downloads are blocked anyway, and the dialog needs real versions.
                    statuses = manager.inspect_copies(statuses)
                    damaged = next(status for status in statuses if status.damaged)
                    recovery = recovery_options(manager, damaged.spec.distribution)
                    state = replace(state, recovery=recovery)
                self.events.put(("tools_local", statuses, state))
                if all(status.usable for status in statuses):
                    targets = manager.impersonation_targets(ToolPaths.active(statuses).yt_dlp)
                    self.events.put(("impersonation_targets", targets))
                    statuses = manager.inspect_copies(statuses)
                    if WINGET_MAINTENANCE:
                        winget = WingetMaintenance(manager)
                        statuses = winget.check_updates(statuses)
                        state = replace(state, pins=winget.read_pins())
                    catalog = ReleaseCatalog(ReleaseClient(manager.runner.check_cancelled))
                    statuses = find_releases(statuses, catalog)
                    errors.forget_solved(statuses)
                    state = replace(state, errors=errors.load())
                    self.events.put(("tools_updates", statuses, state))
            except Cancelled:
                pass
            except Exception as exc:
                self.events.put(("tools_check_error", str(exc)))

        self.check_worker = threading.Thread(target=check)
        self.check_worker.start()

    def _tools_local(self, statuses: list[ToolStatus], state: UpdateState) -> None:
        self._set_tool_statuses(statuses, state)
        self.tools_ready = all(status.usable for status in statuses)
        self._set_busy(bool(self.worker and self.worker.is_alive()))
        if self.closing:
            return
        for status in statuses:
            self._log(f"{status.spec.name}: {status.version or status.error}")
        if self.tools_ready:
            self.status_label.configure(text="Ready; checking for tool updates...")
            return
        broken = broken_distributions(statuses)
        if not broken:
            self.install_button.pack_forget()
            self.status_label.configure(text="A tool cannot be used; downloads are blocked")
            self._show_damage_dialog()
            return
        self.status_label.configure(text="Required tools are missing; downloads are blocked")
        self.install_button.configure(
            text="Download tools", command=lambda: self._request_install(broken)
        )
        if platforms.can_download_tools():
            self.install_button.pack(side="left")
        else:
            self.install_button.pack_forget()
        if not self._install_offered:
            self._install_offered = True
            self._request_install(broken)

    def _tools_updates(self, statuses: list[ToolStatus], state: UpdateState) -> None:
        self._set_tool_statuses(statuses, state)
        pending = pending_updates(statuses, state.pins)
        self._notice_pending = bool(pending) and not self._notice_shown
        self._offer_pending = (
            not self.managed_tools_offered
            and platforms.can_download_tools()
            and bool(external_distributions(statuses))
        )
        if pending:
            self.install_button.configure(text="Update tools", command=self._show_update_notice)
            self.install_button.pack(side="left")
        else:
            self.install_button.pack_forget()
        for status in statuses:
            self._log(f"{status.spec.name}: {status.update_message}")
        if state.pins is not None:
            for status in statuses:
                if status.spec is YT_DLP and status.shadows_winget:
                    self._log(shadow_notice(status))
            if state.pins.error:
                self._log(f"winget pins unknown, nothing will be updated: {state.pins.error}")
            for package in sorted(state.pins.packages):
                self._log(f"Pinned in winget, not updated by this app: {package}")
        busy = bool(self.worker and self.worker.is_alive())
        self._set_busy(busy)
        if not busy:
            self.status_label.configure(
                text="Ready; another copy of yt-dlp is in use (see Tools)"
                if state.pins is not None and any(s.shadows_winget for s in statuses)
                else "Ready; updates available"
                if pending
                else "Ready; updates on hold, winget pins could not be read (see Tools)"
                if state.pins is not None and state.pins.error and available_updates(statuses)
                else "Ready"
                if all(s.update in {"current", "available"} for s in statuses)
                else "Ready; update status could not be verified"
                if any(s.origin == "managed" and s.update == "unknown" for s in statuses)
                else "Ready; some tools are not updated by this app (see Tools)"
            )

    def _input_changed(self, *_args: str) -> None:
        self.imported_links = []
        self.imported_name = None
        self.range_start.set("")
        self.range_end.set("")
        state = "disabled"
        try:
            source = classify_url(self.url.get())
            if source.kind in {"video", "ambiguous"}:
                state = "normal"
            label = {
                "video": "Video detected",
                "playlist": "Playlist detected",
                "ambiguous": "Video and playlist detected; you will choose before downloading",
            }[source.kind]
        except ValueError:
            label = "Paste a video or playlist link, or import a TXT file."
        self.input_label.configure(text=label)
        self.start_entry.configure(state=state)
        self.end_entry.configure(state=state)

    def _import_links(self) -> None:
        filename = filedialog.askopenfilename(
            title="Import video links", filetypes=[("UTF-8 text files", "*.txt")]
        )
        if not filename:
            return
        try:
            imported = parse_text_links(Path(filename).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError) as exc:
            messagebox.showerror("Import failed", f"Could not read the UTF-8 file.\n{exc}")
            return
        problems = imported.issues + imported.duplicates
        for problem in problems:
            self._log(problem)
        if not imported.links:
            messagebox.showerror(
                "Import failed",
                "No valid individual video links were found.\n" + "\n".join(problems[:8]),
            )
            return
        if problems and not messagebox.askyesno(
            "Review import",
            f"Found {len(imported.links)} unique video links, "
            f"{len(imported.issues)} invalid lines and {len(imported.duplicates)} duplicates.\n\n"
            + "\n".join(problems[:8])
            + "\n\nImport only the valid unique links? Full details are in the log.",
        ):
            return
        self.url.set(f"TXT: {Path(filename).name}")
        self.imported_links = imported.requests
        self.imported_name = Path(filename).stem
        self.input_label.configure(text=f"Imported {len(imported.links)} videos in file order")

    def _add_track(self, audio: bool, label: str) -> None:
        language = language_options(audio).get(label)
        if language is None:
            return
        values = self.audio_languages if audio else self.subtitle_languages
        if language.lower() not in [code.lower() for code in values]:
            values.append(language)
        self._render_tracks()
        listing = self.audio_list if audio else self.subtitle_list
        index = next(i for i, code in enumerate(values) if code.lower() == language.lower())
        listing.selection_clear(0, "end")
        listing.selection_set(index)
        listing.see(index)
        (self.language_menu if audio else self.subtitle_menu).set("Add language...")

    def _selected_track(self, audio: bool) -> str | None:
        listing = self.audio_list if audio else self.subtitle_list
        selection = listing.curselection()  # type: ignore[no-untyped-call]
        values = self.audio_languages if audio else self.subtitle_languages
        return values[selection[0]] if selection else None

    def _remove_selected_track(self, audio: bool) -> None:
        language = self._selected_track(audio)
        if language is not None:
            self._remove_track(language, audio)

    def _move_selected_track(self, audio: bool, direction: int) -> None:
        language = self._selected_track(audio)
        if language is not None:
            self._move_track(language, audio, direction)
            listing = self.audio_list if audio else self.subtitle_list
            values = self.audio_languages if audio else self.subtitle_languages
            listing.selection_clear(0, "end")
            listing.selection_set(values.index(language))
            listing.see(values.index(language))

    def _make_default_audio(self) -> None:
        language = self._selected_track(True)
        if language is not None:
            self.default_audio.set(language)
            self._render_tracks()

    def _remove_track(self, language: str, audio: bool) -> None:
        values = self.audio_languages if audio else self.subtitle_languages
        if audio and len(values) == 1:
            messagebox.showwarning("Audio", "At least one audio language is required.")
            return
        values.remove(language)
        if audio and self.default_audio.get() == language:
            self.default_audio.set(values[0])
        self._render_tracks()

    def _move_track(self, language: str, audio: bool, direction: int) -> None:
        values = self.audio_languages if audio else self.subtitle_languages
        index = values.index(language)
        target = index + direction
        if 0 <= target < len(values):
            values[index], values[target] = values[target], values[index]
            self._render_tracks()

    def _render_tracks(self) -> None:
        for audio, listing, values in (
            (True, self.audio_list, self.audio_languages),
            (False, self.subtitle_list, self.subtitle_languages),
        ):
            selection = listing.curselection()  # type: ignore[no-untyped-call]
            selected_index = selection[0] if selection else 0
            listing.delete(0, "end")
            for language in values:
                label = LANGUAGE_NAMES.get(language, LANGUAGES.get(language, language))
                prefix = "* " if audio and language == self.default_audio.get() else "  "
                listing.insert("end", prefix + label)
            if values:
                listing.selection_set(min(selected_index, len(values) - 1))

    def _quality_option(self) -> tuple[tk.StringVar, dict[str, str]]:
        """Return the value that "Quality" edits for what to download, and its labels."""
        if self.content.get() == AUDIO:
            return self.audio_quality, AUDIO_QUALITY_LABELS
        return self.quality, VIDEO_QUALITY_LABELS

    def _show_quality(self) -> None:
        value, labels = self._quality_option()
        self.quality_menu.configure(values=list(labels.values()))
        self.quality_menu.set(labels[value.get()])

    def _quality_changed(self, label: str) -> None:
        value, labels = self._quality_option()
        value.set(next(key for key, name in labels.items() if name == label))

    def _content_changed(self, label: str) -> None:
        """Apply what to download to the next one, and disable what does not affect it."""
        content = next(key for key, name in CONTENT_LABELS.items() if name == label)
        self.content.set(content)
        self._show_quality()
        for controls, contents in self.content_controls:
            self._enable_controls(controls, content in contents)

    @staticmethod
    def _enable_controls(controls: list[Any], enabled: bool) -> None:
        theme = ctk.ThemeManager.theme
        # CustomTkinter only dims the text, so a disabled button would look like the others.
        gray = theme["CTkSegmentedButton"]["fg_color"]
        for control in controls:
            control.configure(state="normal" if enabled else "disabled")
            if isinstance(control, ctk.CTkButton):
                control.configure(fg_color=theme["CTkButton"]["fg_color"] if enabled else gray)
            elif isinstance(control, ctk.CTkCheckBox):
                control.configure(fg_color=theme["CTkCheckBox"]["fg_color"] if enabled else gray)
            elif isinstance(control, ctk.CTkOptionMenu):
                colors = theme["CTkOptionMenu"]
                control.configure(
                    fg_color=colors["fg_color"] if enabled else gray,
                    button_color=colors["button_color"] if enabled else gray,
                )

    def _browse(self) -> None:
        path = filedialog.askdirectory(initialdir=self.destination.get())
        if path:
            self.destination.set(path)

    def _log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _save(self) -> None:
        try:
            save(
                {
                    "destination": self.destination.get(),
                    "audio_languages": self.audio_languages,
                    "subtitle_languages": self.subtitle_languages,
                    "default_audio": self.default_audio.get(),
                    "automatic_subtitles": self.automatic_subtitles.get(),
                    "container": self.output_container.get(),
                    "impersonation": self.impersonation.get(),
                    "missing": self.missing.get(),
                    "retry_wait_seconds": self.retry_wait_seconds,
                    "video_pause_seconds": self.video_pause_seconds,
                    "quality": self.quality.get(),
                    "audio_quality": self.audio_quality.get(),
                    "video_audio_quality": self.video_audio_quality.get(),
                    "ignore_narrator_tracks": self.ignore_narrator_tracks,
                    "playlist_subfolder": self.subfolder.get(),
                    "managed_tools_offered": self.managed_tools_offered,
                    "check_for_updates": self.check_for_updates,
                }
            )
        except OSError as exc:
            self._log(f"Could not save preferences: {exc}")
            messagebox.showwarning("Preferences", f"Could not save preferences.\n{exc}")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        if self.closing:
            return
        self._refresh_tools_window()
        self._refresh_about()
        self.start_button.configure(state="normal" if not busy and self.tools_ready else "disabled")
        self.cancel_button.configure(state="normal" if busy else "disabled")
        self.install_button.configure(state="disabled" if busy else "normal")
        self.import_button.configure(state="disabled" if busy else "normal")

    def _start(self) -> None:
        if not self.tools_ready or (self.worker and self.worker.is_alive()):
            return
        url: str | DownloadRequest | list[DownloadRequest]
        batch_name: str | None = None
        is_playlist = False
        if self.imported_links:
            url = self.imported_links.copy()
            batch_name = self.imported_name
        else:
            try:
                source = classify_url(self.url.get().strip())
            except ValueError as exc:
                messagebox.showerror("Invalid link", str(exc))
                return
            if source.kind == "ambiguous":
                choice = messagebox.askyesnocancel(
                    "Video or playlist?",
                    "This link contains both a video and a playlist.\n\n"
                    "Yes: download the entire playlist.\n"
                    "No: download only this video.\n"
                    "Cancel: go back.",
                )
                if choice is None:
                    return
                is_playlist = choice
            else:
                is_playlist = source.kind == "playlist"
            url = source.playlist_url if is_playlist else source.video_url
            if is_playlist and (self.range_start.get().strip() or self.range_end.get().strip()):
                messagebox.showerror("Time range", "Clear Start and End to download a playlist.")
                return
            if not is_playlist:
                try:
                    time_range = parse_time_range(self.range_start.get(), self.range_end.get())
                except ValueError as exc:
                    messagebox.showerror("Time range", str(exc))
                    return
                if time_range:
                    url = DownloadRequest(url, time_range)
        folder = Path(self.destination.get().strip()).expanduser()
        if not str(self.destination.get()).strip():
            messagebox.showerror("Folder", "Choose a destination folder.")
            return
        prefs = Preferences(
            missing=self.missing.get(),
            quality=self.quality.get(),
            playlist_subfolder=self.subfolder.get(),
            audio_languages=tuple(self.audio_languages),
            subtitle_languages=tuple(self.subtitle_languages),
            default_audio=self.default_audio.get(),
            automatic_subtitles=self.automatic_subtitles.get(),
            container=self.output_container.get(),
            impersonation=self.impersonation.get(),
            retry_wait_seconds=self.retry_wait_seconds,
            video_pause_seconds=self.video_pause_seconds,
            content=self.content.get(),
            audio_quality=self.audio_quality.get(),
            video_audio_quality=self.video_audio_quality.get(),
            ignore_narrator_tracks=self.ignore_narrator_tracks,
        )
        try:
            prefs.validate()
        except ValueError as exc:
            messagebox.showerror("Preferences", str(exc))
            return
        self._save()
        self.bar.set(0)
        self._set_busy(True)
        engine = DownloadEngine(
            lambda s: self.events.put(("status", s)),
            lambda n, t, p: self.events.put(("progress", n, t, p)),
            tools=ToolPaths.active(self.tool_statuses),
        )
        self.engine = engine

        def work() -> None:
            try:
                result = engine.download(url, folder, is_playlist, prefs, batch_name=batch_name)
                self.events.put(("done", result))
            except Cancelled:
                self.events.put(("stopped", engine.report))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        self.worker = threading.Thread(target=work)
        self.worker.start()

    def _cancel(self) -> None:
        if self.engine:
            self.engine.cancel()
            self.cancel_button.configure(state="disabled")
            self._log("Cancellation requested.")

    def _request_install(self, distributions: list[Distribution]) -> None:
        """Ask GitHub what would be downloaded; the user confirms it afterwards."""
        if not platforms.can_download_tools():
            names = [
                status.spec.name
                for status in self.tool_statuses
                if status.spec.distribution in distributions and not status.usable
            ]
            messagebox.showerror("Required tools", no_download_text(names))
            return

        def query(manager: ToolManager, log: Callable[[str], None]) -> list[Release] | str:
            log(f"Looking for {join_labels(distributions)} on GitHub...")
            catalog = ReleaseCatalog(ReleaseClient(manager.runner.check_cancelled))
            try:
                return [catalog.required(distribution) for distribution in distributions]
            except ManagedError as exc:
                return str(exc)

        def confirm(found: list[Release] | str) -> None:
            if isinstance(found, str):
                self._explain_unavailable(distributions, found)
            else:
                self._confirm_install(found)

        self._run_tool_job(query, "query", confirm)

    def _explain_unavailable(self, distributions: list[Distribution], reason: str) -> None:
        self.status_label.configure(text="Nothing was downloaded")
        if messagebox.askretrycancel(
            "Tools",
            f"The app could not find out what to download: {reason}.\n\n"
            f"Retry, or install {join_labels(distributions)} yourself so that they are in PATH "
            "and restart the app. You can also try again later in Tools.",
        ):
            self._request_install(distributions)

    def _confirm_install(self, releases: list[Release]) -> None:
        """Name tools, versions, source and sizes before anything is downloaded."""
        details = "\n\n".join(
            f"{release.title} ({size_text(release)})\ngithub.com/{release.repository}"
            for release in releases
        )
        missing = broken_distributions(self.tool_statuses)
        reason = (
            "Downloads need tools that are missing or do not work.\n\n"
            if any(release.distribution in missing for release in releases)
            else ""
        )
        profile = "Windows user profile" if platforms.on_windows() else "user folder"
        if messagebox.askyesno(
            "Download tools",
            f"{reason}Download these tools and use them in this app?\n\n{details}\n\n"
            f"Only this app uses them. They are stored in your {profile}, not next to "
            "the app or in your downloads. Other copies installed on this computer do not change.",
        ):
            self._install(releases)
        else:
            self.status_label.configure(text="Nothing was downloaded")

    def _install(self, releases: list[Release]) -> None:
        self._change_tools(lambda manager, log: install_releases(manager, releases, log))

    def _update_tools(self, updates: list[ToolUpdate]) -> None:
        """Run exactly the updates confirmed in the notice."""
        releases = [update.release for update in updates if update.release is not None]
        packages = [update.package for update in updates if update.release is None]

        def update(manager: ToolManager, log: Callable[[str], None]) -> ToolChanges:
            changes = install_releases(manager, releases, log, errors=UpdateErrors())
            if packages:
                # The pins are read again, so one added after the notice is respected.
                pinned = WingetMaintenance(manager).update(packages, log)
                kept = [f"{package}: not updated, it is pinned in winget" for package in pinned]
                changes = replace(changes, failures=(*changes.failures, *kept))
            return changes

        self._change_tools(update)

    def _try_latest(self, distribution: Distribution, channel: Channel) -> None:
        """Ask GitHub for the latest release, without the waiting period."""

        def query(manager: ToolManager, log: Callable[[str], None]) -> Release:
            log(f"Looking for the latest {distribution.label} on GitHub...")
            client = ReleaseClient(manager.runner.check_cancelled)
            found = newest(client.releases(distribution, channel), datetime.now(UTC), timedelta(0))
            if found is None:
                raise ManagedError(f"GitHub has no {distribution.label} release to download")
            return found

        self._run_tool_job(query, "query", self._confirm_latest)

    def _confirm_latest(self, release: Release) -> None:
        """Name version, source, size and age before anything is downloaded."""
        label = release.distribution.label
        current = next(
            (s for s in self.tool_statuses if s.spec.distribution is release.distribution), None
        )
        if current is not None and current.usable and release.reported_by(current.version):
            self._tool_result = f"You already have the latest version: {release.title}."
            self.status_label.configure(text=self._tool_result)
            self._refresh_tools_window()
            messagebox.showinfo("Try latest", self._tool_result + "\nNothing was downloaded.")
            return
        warnings = [NIGHTLY_WARNING] if release.channel == "nightly" else []
        age = release.age(datetime.now(UTC))
        if age is not None and age < WAITING_PERIOD:
            warnings.append(
                f"This version has been public for only {age_text(age)}. The app normally waits "
                f"{WAITING_PERIOD.days} days, because a broken or malicious release is usually "
                "withdrawn soon after it is published."
            )
        if messagebox.askyesno(
            "Try latest",
            f"Download {label} and use it in this app?\n\n"
            f"Version: {release.shown_version}\n"
            f"Channel: {CHANNEL_LABELS[release.channel]}\n"
            f"Published: {age_text(age) + ' ago' if age is not None else 'unknown'}\n"
            f"Size: {size_text(release)}\n"
            f"Source: github.com/{release.repository}\n\n"
            + "".join(f"{warning}\n\n" for warning in warnings)
            + f'Any other {label} installed on this computer does not change. "Go back" in Tools '
            "returns to the one you use now.",
        ):
            self._install([release])
        else:
            self.status_label.configure(text="Nothing was downloaded")

    def _go_back(self, distribution: Distribution) -> None:
        self._change_tools(
            lambda manager, _log: ToolChanges(
                (ManagedTool(manager, distribution=distribution).go_back(),)
            )
        )

    def _use_source(self, distribution: Distribution, source: Source) -> None:
        self._change_tools(
            lambda manager, _log: ToolChanges(
                (ManagedTool(manager, distribution=distribution).use(source),)
            )
        )

    def _reinstall(self, distribution: Distribution, source: Source) -> None:
        """Replace a damaged copy with the version that the dialog has just named."""
        if source.channel is None or distribution is FFMPEG_DISTRIBUTION:
            # The record does not say which build of FFmpeg it was, and old ones are deleted.
            self._request_install([distribution])
        else:
            self._install([Release(source.channel, source.version, distribution)])

    def _change_tools(
        self, operation: Callable[[ToolManager, Callable[[str], None]], ToolChanges]
    ) -> None:
        """Run an operation that changes tools; downloads wait for the check after it."""
        if self.worker and self.worker.is_alive():
            return
        self.check_event.set()
        self.tools_ready = False
        self._run_tool_job(operation, "tools_changed")

    def _tools_changed(self, changes: ToolChanges) -> None:
        """Report the tools now in use and check them again."""
        lines = [f"Now using {in_use_text(status)}." for status in changes.changed]
        lines += [f"Not changed. {failure}" for failure in changes.failures]
        text = "\n".join(lines)
        self._tool_result = text
        self._log(text)
        # The window must not name the replaced copies while the new check runs.
        new = {status.spec: status for status in changes.changed}
        self.tool_statuses = [new.get(status.spec, status) for status in self.tool_statuses]
        self._set_busy(False)
        if not self.closing:
            self._begin_tool_check()
            show = messagebox.showwarning if changes.failures else messagebox.showinfo
            show("Tools", text[:1500])

    def _show_damage_dialog(self) -> None:
        """Offer the alternatives to a damaged copy, after a check or from Tools."""
        damaged = next((s for s in self.tool_statuses if s.damaged), None)
        if damaged is None or self.closing or self._busy:
            return
        if self._damage_dialog is not None and self._damage_dialog.winfo_exists():
            return
        actions = RepairActions(self._use_source, self._reinstall)
        self._damage_dialog = DamagedCopyDialog(
            self, damaged, repair_options(damaged, self.update_state, actions)
        )

    def _run_tool_job(
        self,
        operation: Callable[[ToolManager, Callable[[str], None]], T],
        event: str,
        on_result: Callable[[T], None] | None = None,
    ) -> None:
        """Run a cancellable operation and deliver its result, and who handles it, as an event."""
        if self.worker and self.worker.is_alive():
            return
        self._tool_result = ""
        self._set_busy(True)
        engine = DownloadEngine(lambda s: self.events.put(("status", s)), lambda *_: None)
        self.engine = engine

        def work() -> None:
            try:
                if self.check_worker:
                    self.check_worker.join()
                manager = ToolManager(engine.cancel_event)
                result = operation(manager, lambda s: self.events.put(("status", s)))
                self.events.put((event, result, on_result))
            except Cancelled:
                self.events.put(("stopped", None))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        self.worker = threading.Thread(target=work)
        self.worker.start()

    def _update_application(self, release: Release) -> None:
        """Replace the executable with the version that the user confirmed in the notice."""
        if self.instances is None or (self.worker and self.worker.is_alive()):
            return
        self._update_page = release_page(release)
        self._set_busy(True)
        engine = DownloadEngine(lambda _text: None, lambda *_: None)
        self.engine = engine
        self._application_progress = ApplicationProgress(
            self, release.version, self._cancel_application_update
        )
        self.clean_event.set()
        cleaning, instances = self.clean_worker, self.instances
        runner = ProcessRunner(engine.cancel_event)

        def log(text: str) -> None:
            self.events.put(("update_status", text))

        def work() -> None:
            checks_stopped = False
            try:
                if cleaning is not None:
                    cleaning.join()
                updater = Updater(instances, runner, release_client(runner.check_cancelled), log)
                staged = updater.prepare(
                    release, lambda percentage: self.events.put(("update_progress", percentage))
                )
                try:
                    # They could import modules, which is not possible during the replacement.
                    checks_stopped = True
                    self._stop_checks(runner.check_cancelled)
                    instances.reserve()
                    try:
                        self._wait_for_window(runner.check_cancelled)
                    except BaseException:
                        instances.open_gate()
                        raise
                except BaseException:
                    updater.discard(staged)
                    raise
                updater.replace(staged, release.version)
                self.events.put(("update_opened",))
            except Cancelled:
                self.events.put(("update_failed", None, checks_stopped))
            except Exception as exc:
                self.events.put(("update_failed", exc, checks_stopped))

        self.worker = threading.Thread(target=work)
        self.worker.start()

    def _stop_checks(self, check_cancelled: Callable[[], None]) -> None:
        """Cancel the background checks and wait for them, from the thread of the update."""
        self.check_event.set()
        self.release_event.set()
        for worker in (self.check_worker, self.release_worker):
            while worker is not None and worker.is_alive():
                check_cancelled()
                worker.join(POLL_MILLISECONDS / 1000)

    def _wait_for_window(self, check_cancelled: Callable[[], None]) -> None:
        """Wait until the window has saved the preferences and accepts nothing else."""
        ready = threading.Event()
        self.events.put(("update_replacing", ready))
        ready.wait()
        if not self._replacing:
            check_cancelled()

    def _begin_replacement(self, ready: threading.Event) -> None:
        """Stop accepting actions, unless the user has just cancelled."""
        if dialog_open():
            # The question about closing the window has to be answered before.
            self.after(POLL_MILLISECONDS, lambda: self._begin_replacement(ready))
            return
        try:
            if self.engine and not self.engine.cancel_event.is_set():
                self._replacing = True
                if self._application_progress is not None:
                    self._application_progress.lock()
                self._save()
        finally:
            ready.set()  # The worker waits for it without a limit.

    def _cancel_application_update(self) -> None:
        if self.engine and self._application_progress is not None:
            self.engine.cancel()
            self._application_progress.lock()
            self._application_progress.show_status("Cancelling...")

    def _application_update_failed(self, error: Exception | None, checks_stopped: bool) -> None:
        """Explain a failure or a cancellation and let the current version continue."""
        if isinstance(error, RestoreError) and self._application_progress is not None:
            # Nothing can be imported any more, so the window can only be closed.
            self._log(str(error))
            self._application_progress.show_fatal(str(error), self._end)
            set_close_action(self, self._end)
            return
        self._replacing = False
        if self._application_progress is not None:
            self._application_progress.destroy()
        self._set_busy(False)
        text = "The update was cancelled." if error is None else f"Not updated. {error}"
        self._log(text)
        self.status_label.configure(text=text.partition("\n")[0][:160])
        if self.closing:
            return
        if checks_stopped:
            self._begin_tool_check()
            if self._checking_release:
                self._checking_release = False
                self._release_result = ""
                self._refresh_about()
        if isinstance(error, UpdateError) and error.offer_page:
            if messagebox.askyesno(
                "Update",
                f"{error}\n\nOpen the page of the new version to download it yourself?",
            ):
                open_link(self, self._update_page)
        elif error is not None:
            messagebox.showerror("Update", text[:700])

    def _end(self) -> None:
        """End without saving the preferences, which the new version may have changed."""
        self.closing = True
        self.destroy()

    def _poll(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "tools_local":
                    if not self.closing:
                        self._tools_local(event[1], event[2])
                elif kind == "impersonation_targets":
                    self._set_impersonation_profiles(event[1])
                elif kind == "tools_updates":
                    if not self.closing:
                        self._tools_updates(event[1], event[2])
                elif kind == "release":
                    self._release_checked(event[1], event[2])
                elif kind == "release_error":
                    self._release_unknown(event[1], event[2])
                elif kind == "update_status":
                    self._log(event[1])
                    if self._application_progress is not None:
                        self._application_progress.show_status(event[1])
                elif kind == "update_progress":
                    if self._application_progress is not None:
                        self._application_progress.show_download(event[1])
                elif kind == "update_replacing":
                    self._begin_replacement(event[1])
                elif kind == "update_opened":
                    self._end()
                    return
                elif kind == "update_failed":
                    self._application_update_failed(event[1], event[2])
                elif kind == "tools_check_error":
                    self._log("Tool check failed: " + event[1])
                    if self.tools_ready and not (self.worker and self.worker.is_alive()):
                        self.status_label.configure(
                            text="Ready; update status could not be verified"
                        )
                    if not self.tools_ready and not self.closing:
                        if messagebox.askretrycancel("Tool check failed", event[1]):
                            self._begin_tool_check()
                        else:
                            self._close()
                elif kind == "status":
                    # A message can have more lines; the log shows them all.
                    self.status_label.configure(text=event[1].partition("\n")[0][:160])
                    self._log(event[1])
                elif kind == "progress":
                    _, n, total, percentage = event
                    try:
                        ratio = float(percentage.rstrip("%")) / 100
                    except ValueError:
                        ratio = 0
                    self.bar.set(min(1, max(0, (n - 1 + ratio) / total)))
                elif kind == "done":
                    report = event[1]
                    self._set_busy(False)
                    if not report["not_processed"]:
                        self.bar.set(1)
                    summary = session_summary(report)
                    self._log(summary)
                    self.status_label.configure(
                        text="Stopped: YouTube is rejecting requests"
                        if report["not_processed"]
                        else "Finished with errors"
                        if report["failed"]
                        else f"Finished; some {_parts(report)} are missing"
                        if report["incomplete"]
                        else "Finished"
                    )
                    if not self.closing:
                        messagebox.showinfo("Download report", summary)
                elif kind == "stopped":
                    report = event[1]
                    if not report:
                        self._tool_result = "The last operation was cancelled."
                    self._set_busy(False)
                    self.status_label.configure(text="Operation cancelled")
                    self._log("Operation cancelled. Available partial files have been kept.")
                    if report:
                        self._log(f"Partial report: {report['report_path']}")
                    elif not self.closing:
                        self._begin_tool_check()
                elif kind == "query":
                    self._set_busy(False)
                    if not self.closing:
                        event[2](event[1])
                elif kind == "tools_changed":
                    self._tools_changed(event[1])
                elif kind == "error":
                    if not (self.engine and self.engine.report):
                        self._tool_result = f"The last operation failed: {event[1][:300]}"
                    self._set_busy(False)
                    self._log(event[1])
                    self.status_label.configure(text="Error")
                    if self.engine and self.engine.report:
                        self._log(f"Report: {self.engine.report['report_path']}")
                    if not self.closing:
                        messagebox.showerror("Error", event[1][:700])
                        if not self.tools_ready:
                            self._begin_tool_check()
        except queue.Empty:
            pass
        self._show_pending_notice()
        self.after(POLL_MILLISECONDS, self._poll)

    def _close(self) -> None:
        if self.closing or self._replacing:
            return
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("Close", "An operation is running. Cancel it and close?"):
                return
        self._save()
        self.closing = True
        self.start_button.configure(state="disabled")
        self.install_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        self.import_button.configure(state="disabled")
        self.check_event.set()
        self.release_event.set()
        self.clean_event.set()
        if self.engine:
            self.engine.cancel()
        self.status_label.configure(text="Closing; waiting for child processes…")
        self._finish_close()

    def _finish_close(self) -> None:
        workers = (self.worker, self.check_worker, self.release_worker, self.clean_worker)
        if any(worker is not None and worker.is_alive() for worker in workers):
            self.after(POLL_MILLISECONDS, self._finish_close)
            return
        self.destroy()


def main() -> None:
    """Start the application, or only check its startup with --smoke-test.

    An installed version opens the one that replaces it with --after-update.
    """
    parser = argparse.ArgumentParser(description="YouTube Smart Downloader")
    # Installed versions start newer ones with these two options, so they cannot change.
    for option in (SMOKE_TEST_OPTION, AFTER_UPDATE_OPTION):
        parser.add_argument(option, type=Path, metavar="RESULT_JSON", help=argparse.SUPPRESS)
    args = parser.parse_args()
    platforms.release_library_path()
    instances = None
    if can_replace_itself() and args.smoke_test is None:
        instances = Instances()
        try:
            instances.enter(use_gate=args.after_update is None)
        except StartError as exc:
            messagebox.showinfo(APP_NAME, str(exc))
            return
    app = App(
        hidden=args.smoke_test is not None,
        looks_for_versions=can_look_for_versions() and args.smoke_test is None,
        instances=instances,
        update_result=args.after_update,
    )
    if args.smoke_test is not None:
        # Exercise real Tk/CTk initialization and the event loop in the frozen executable.
        def finish_smoke() -> None:
            statuses = [
                ToolStatus(spec, path="smoke-test", version="test", update="current")
                for spec in SPECS
            ]
            state = UpdateState()
            # The offer of managed tools is a native dialog, which would wait for the user.
            app.managed_tools_offered = True
            app._tools_local(statuses, state)
            app._tools_updates(statuses, state)
            assert app.tools_ready and app.start_button.cget("state") == "normal"
            assert not app.install_button.winfo_manager()
            app.url.set("https://www.youtube.com/watch?v=abcdefghijk&list=PL_test")
            assert "Video and playlist" in app.input_label.cget("text")
            assert app.start_entry.cget("state") == "normal"
            app.range_start.set("01:30")
            app.range_end.set("03:00")
            app.url.set("https://www.youtube.com/playlist?list=PL_test")
            assert app.start_entry.cget("state") == app.end_entry.cget("state") == "disabled"
            assert app.range_start.get() == app.range_end.get() == ""
            app.url.set("TXT: clips.txt")
            assert app.start_entry.cget("state") == "disabled"
            shown = (app.audio_list.get(0, "end"), app.container_menu.get())
            assert app.content.get() == VIDEO and shown[0]
            qualities = {
                content: AUDIO_QUALITY_LABELS[app.audio_quality.get()]
                if content == AUDIO
                else VIDEO_QUALITY_LABELS[app.quality.get()]
                for content in CONTENT_LABELS
            }
            assert app.quality_menu.get() == qualities[VIDEO]
            for content in (SUBTITLES, AUDIO, VIDEO):
                app._content_changed(CONTENT_LABELS[content])
                assert app.content.get() == content
                for controls, contents in app.content_controls:
                    control_state = "normal" if content in contents else "disabled"
                    assert controls
                    assert all(str(x.cget("state")) == control_state for x in controls)
                assert shown == (app.audio_list.get(0, "end"), app.container_menu.get())
                assert app.quality_menu.get() == qualities[content]
            assert app._app_icon.width() == 256
            assert (Path(__file__).with_name("assets") / "app-icon.ico").is_file()
            app._show_about()
            about = app._about_window
            assert about is not None and about.winfo_exists()
            about.withdraw()
            assert about.version_label.cget("text") == f"Version {__version__}"
            assert "Copyright (c) 2026 ipeidro" in about.notices.get("1.0", "end")
            # This run does not look for newer versions.
            assert not about.check_button.winfo_manager()
            about.destroy()
            app._show_tools()
            tools = app._tools_window
            assert tools is not None and tools.winfo_exists()
            tools.withdraw()
            assert not tools.advanced.winfo_manager()
            tools.toggle_advanced()
            assert tools.advanced.winfo_manager()
            assert tools.channel == "stable" and len(tools.rows) == 3
            assert all(row.back.cget("state") == "disabled" for row in tools.rows.values())
            assert tools.switch_button.winfo_manager()
            assert "smoke-test" in tools.details.get("1.0", "end")
            tools.destroy()
            deno = Release("stable", "2.9.10", DENO_DISTRIBUTION)
            app.tool_statuses = [
                replace(s, update="available", available_version="2.9.10", release=deno)
                for s in statuses
                if s.spec.distribution is DENO_DISTRIBUTION
            ]
            app._show_update_notice()
            notice = app._update_notice
            assert notice is not None and notice.winfo_exists()
            notice.withdraw()
            assert "deno: test → 2.9.10" in notice.details.get("1.0", "end")
            notice.later_button.invoke()
            assert not notice.winfo_exists() and app.worker is None
            damaged = ToolStatus(YT_DLP, error="Synthetic damage", source=Source("managed"))
            winget = ToolStatus(YT_DLP, "smoke-test", "test", source=Source("winget"))
            app._set_tool_statuses([damaged], UpdateState(recovery=Recovery(winget)))
            app._show_damage_dialog()
            dialog = app._damage_dialog
            assert dialog is not None and dialog.winfo_exists()
            dialog.withdraw()
            assert dialog.buttons[0].cget("text") == "Use the winget copy (version test)"
            dialog.destroy()
            assert app.worker is None
            write_result(args.smoke_test)
            app.destroy()

        app.after(SMOKE_TEST_DELAY_MILLISECONDS, finish_smoke)
    app.mainloop()


if __name__ == "__main__":
    main()
