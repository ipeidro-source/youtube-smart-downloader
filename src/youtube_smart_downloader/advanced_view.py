"""Window of the settings that most downloads do not need to change."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import customtkinter as ctk

from .app_update_view import CHECK_LABEL
from .core import (
    ADVANCED_SETTINGS_LABEL,
    AUDIO,
    BEST_AUDIO,
    COMPATIBLE_AUDIO,
    CONTENT_LABELS,
    FALLBACK_LABEL,
    IGNORE_NARRATOR_LABEL,
    IMPERSONATION_LABEL,
    MISSING_AUDIO_LABEL,
    Preferences,
)
from .limits import RETRY_WAIT, VIDEO_PAUSE, WaitSetting

RETRY_WAIT_LABEL = "Wait before trying again"
VIDEO_PAUSE_LABEL = "Pause between videos"
SKIP_LABEL = "Skip video"
AUTOMATIC_LABEL = "Automatic"
VIDEO_AUDIO_LABEL = "Audio in videos"
VIDEO_AUDIO_QUALITY_LABELS = {
    BEST_AUDIO: "Best quality",
    COMPATIBLE_AUDIO: "Most compatible (AAC)",
}


@dataclass(frozen=True)
class AdvancedSettings:
    """Values of the window. The defaults of a download are the ones of Preferences."""

    missing: str = Preferences.missing
    impersonation: str = Preferences.impersonation
    retry_wait_seconds: int = Preferences.retry_wait_seconds
    video_pause_seconds: int = Preferences.video_pause_seconds
    video_audio_quality: str = Preferences.video_audio_quality
    check_for_updates: bool = True
    ignore_narrator_tracks: bool = Preferences.ignore_narrator_tracks


def parse_wait(text: str, label: str, setting: WaitSetting) -> int:
    """Read a wait typed by the user. Raise ValueError, naming the field and its range."""
    text = text.strip()
    # Only ASCII digits: int() also accepts signs, underscores and other digits.
    value = int(text) if text.isascii() and text.isdigit() else None
    if value is None or not setting.valid(value):
        raise ValueError(
            f'"{label}" must be a whole number from {setting.minimum} to {setting.maximum}.'
        )
    return value


def impersonation_label(profile: str) -> str:
    """Return the visible name of an impersonation profile."""
    return AUTOMATIC_LABEL if profile == Preferences.impersonation else profile.title()


class AdvancedWindow(ctk.CTkToplevel):
    """Edit the advanced settings. Nothing changes until the user saves them."""

    def __init__(
        self,
        master: ctk.CTk,
        current: AdvancedSettings,
        profiles: list[str],
        on_save: Callable[[AdvancedSettings], None],
    ) -> None:
        super().__init__(master)
        self.on_save = on_save
        self.title(ADVANCED_SETTINGS_LABEL)
        if os.name == "nt":
            self.iconbitmap(str(Path(__file__).with_name("assets") / "app-icon.ico"))
        self.geometry("540x545")
        self.minsize(520, 535)
        self.transient(master)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=16, pady=12)
        ctk.CTkButton(
            buttons,
            text="Restore defaults",
            width=130,
            fg_color="#555",
            command=lambda: self.show(AdvancedSettings()),
        ).pack(side="left")
        ctk.CTkButton(buttons, text="Save", width=90, command=self.save).pack(side="right")
        ctk.CTkButton(buttons, text="Cancel", width=90, fg_color="gray", command=self.destroy).pack(
            side="right", padx=(0, 8)
        )
        self.error = ctk.CTkLabel(
            self, text="", text_color=("#b00020", "#ff7b7b"), wraplength=490, justify="left"
        )
        self.error.pack(side="bottom", anchor="w", padx=16)
        self.form = ctk.CTkFrame(self, fg_color="transparent")
        self.form.pack(fill="both", expand=True, padx=16, pady=(8, 0))
        self.form.grid_columnconfigure(0, weight=1)
        self._heading(0, "Download")
        self.missing_menu = ctk.CTkOptionMenu(
            self.form, values=[SKIP_LABEL, FALLBACK_LABEL], width=180
        )
        self._row(
            1,
            MISSING_AUDIO_LABEL,
            "When a video has none of your audio languages",
            self.missing_menu,
        )
        self.video_audio_menu = ctk.CTkOptionMenu(
            self.form, values=list(VIDEO_AUDIO_QUALITY_LABELS.values()), width=180
        )
        self._row(
            3,
            VIDEO_AUDIO_LABEL,
            f'It does not affect "{CONTENT_LABELS[AUDIO]}"',
            self.video_audio_menu,
        )
        self.narrator_switch = ctk.CTkSwitch(self.form, text="", width=40)
        self._row(
            5,
            IGNORE_NARRATOR_LABEL,
            "Audio description of what happens on screen",
            self.narrator_switch,
        )
        self.impersonation_menu = ctk.CTkOptionMenu(self.form, width=180)
        self._row(
            7, IMPERSONATION_LABEL, "Browser that the requests imitate", self.impersonation_menu
        )
        self._heading(9, "YouTube limits")
        self.retry_wait = self._seconds(
            10, RETRY_WAIT_LABEL, "One retry, after a limit or a bot check", RETRY_WAIT
        )
        self.video_pause = self._seconds(
            12, VIDEO_PAUSE_LABEL, "Only in playlists and imported lists", VIDEO_PAUSE
        )
        self._heading(14, "Application")
        self.check_switch = ctk.CTkSwitch(self.form, text="", width=40)
        self._row(15, CHECK_LABEL, "It asks GitHub. Nothing is downloaded", self.check_switch)
        self.set_profiles(profiles)
        self.show(current)

    def _heading(self, row: int, text: str) -> None:
        ctk.CTkLabel(self.form, text=text, font=ctk.CTkFont(size=15, weight="bold")).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

    def _row(self, row: int, label: str, hint: str, control: ctk.CTkBaseClass) -> None:
        ctk.CTkLabel(self.form, text=label, height=22).grid(
            row=row, column=0, sticky="w", pady=(4, 0)
        )
        ctk.CTkLabel(
            self.form,
            text=hint,
            height=18,
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray65"),
        ).grid(row=row + 1, column=0, sticky="w")
        control.grid(row=row, column=1, rowspan=2, sticky="e", padx=(12, 0), pady=(4, 0))

    def _seconds(self, row: int, label: str, hint: str, setting: WaitSetting) -> ctk.CTkEntry:
        field = ctk.CTkFrame(self.form, fg_color="transparent")
        entry = ctk.CTkEntry(field, width=70, justify="right")
        entry.pack(side="left")
        ctk.CTkLabel(field, text="seconds").pack(side="left", padx=(8, 0))
        self._row(row, label, f"{hint} ({setting.minimum} to {setting.maximum})", field)
        return entry

    def set_profiles(self, profiles: list[str]) -> None:
        """List the browsers that yt-dlp can imitate, without changing the choice."""
        self.impersonation_menu.configure(
            values=[AUTOMATIC_LABEL, *(impersonation_label(name) for name in profiles)]
        )

    def show(self, settings: AdvancedSettings) -> None:
        """Fill in the fields."""
        self.missing_menu.set(SKIP_LABEL if settings.missing == "skip" else FALLBACK_LABEL)
        self.video_audio_menu.set(VIDEO_AUDIO_QUALITY_LABELS[settings.video_audio_quality])
        self.impersonation_menu.set(impersonation_label(settings.impersonation))
        for entry, value in (
            (self.retry_wait, settings.retry_wait_seconds),
            (self.video_pause, settings.video_pause_seconds),
        ):
            entry.delete(0, "end")
            entry.insert(0, str(value))
        for switch, on in (
            (self.narrator_switch, settings.ignore_narrator_tracks),
            (self.check_switch, settings.check_for_updates),
        ):
            if on:
                switch.select()
            else:
                switch.deselect()
        self.error.configure(text="")

    def save(self) -> None:
        """Deliver the values and close, or say which one is wrong."""
        try:
            retry_wait = parse_wait(self.retry_wait.get(), RETRY_WAIT_LABEL, RETRY_WAIT)
            video_pause = parse_wait(self.video_pause.get(), VIDEO_PAUSE_LABEL, VIDEO_PAUSE)
        except ValueError as exc:
            self.error.configure(text=str(exc))
            return
        profile = self.impersonation_menu.get()
        video_audio = self.video_audio_menu.get()
        self.on_save(
            AdvancedSettings(
                "skip" if self.missing_menu.get() == SKIP_LABEL else "fallback",
                Preferences.impersonation if profile == AUTOMATIC_LABEL else profile.lower(),
                retry_wait,
                video_pause,
                next(k for k, label in VIDEO_AUDIO_QUALITY_LABELS.items() if label == video_audio),
                bool(self.check_switch.get()),
                bool(self.narrator_switch.get()),
            )
        )
        self.destroy()
