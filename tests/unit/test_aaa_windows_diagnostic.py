"""Temporary: find out what makes Tk fail on Windows. It is removed before the review."""

import subprocess
import sys

import pytest

PROGRAM = """
import gc, sys, time, faulthandler
import customtkinter as ctk
from unittest.mock import Mock
from youtube_smart_downloader import about
from youtube_smart_downloader.app import App
from youtube_smart_downloader.language_picker import LanguagePicker
faulthandler.enable()
variant = sys.argv[1]
def cycle():
    if "picker" in variant:
        window = ctk.CTk()
        picker = LanguagePicker(window, {"a": "a", "b": "b"}, print)
        picker._open()
    else:
        window = App(hidden=True)
        window.deiconify()
        if "link" in variant:
            about.LinkWindow(window, "https://example.com")
    if "settle" in variant:
        end = time.monotonic() + 0.3
        while time.monotonic() < end:
            window.update()
            time.sleep(0.01)
    elif "update" in variant:
        window.update()
    window.closing = True
    window.destroy()
for number in range(40):
    print(number, flush=True)
    cycle()
    gc.collect()
print("finished", flush=True)
"""
VARIANTS = ["app", "app-update", "app-link", "app-link-update", "app-link-settle"]
VARIANTS += ["picker", "picker-update", "picker-settle"]


@pytest.mark.skipif(sys.platform != "win32", reason="It looks for a failure of Windows")
def test_diagnostic() -> None:
    lines = []
    for attempt in range(2):
        running = [
            subprocess.Popen(
                [sys.executable, "-c", PROGRAM, variant],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            for variant in VARIANTS
        ]
        for variant, process in zip(VARIANTS, running, strict=True):
            try:
                output = process.communicate(timeout=150)[0]
            except subprocess.TimeoutExpired:
                process.kill()
                output = "TIMEOUT " + process.communicate()[0]
            numbers = [x for x in output.split() if x.isdigit()]
            last = numbers[-1] if "finished" not in output and numbers else "all"
            detail = "" if "finished" in output else output[-1200:]
            lines.append(f"{attempt} {variant}: exit {process.returncode}, cycle {last} {detail}")
    pytest.fail("\n".join(lines))
