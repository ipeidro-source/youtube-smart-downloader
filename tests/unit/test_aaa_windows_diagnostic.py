"""Temporary: confirm why Tcl cannot open its files on Windows. Removed before the review."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

PROGRAM = """
import tkinter
import pytest

@pytest.mark.parametrize("number", range(150))
def test_window(number{fixture}):
    window = {create}
    window.update()
    window.destroy()
"""


@pytest.mark.skipif(sys.platform != "win32", reason="It looks for a failure of Windows")
def test_diagnostic(tmp_path: Path) -> None:
    variants = {
        "plain": ("", "tkinter.Tk()"),
        "retry": (", new_window", "new_window(tkinter.Tk)"),
    }
    running = {}
    for attempt in range(4):
        for name, (fixture, create) in variants.items():
            folder = tmp_path / f"{name}{attempt}"
            folder.mkdir()
            conftest = Path(__file__).parents[1] / "conftest.py"
            (folder / "conftest.py").write_text(conftest.read_text("utf-8"), "utf-8")
            (folder / "test_window.py").write_text(
                PROGRAM.format(fixture=fixture, create=create), "utf-8"
            )
            command = [sys.executable, "-m", "pytest", "-q", "--tb=no"]
            running[folder.name] = subprocess.Popen(
                [*command, "-p", "no:cacheprovider", "--rootdir", str(folder), str(folder)],
                cwd=folder,
                env={**os.environ, "COVERAGE_PROCESS_START": ""},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
    lines = []
    for name, process in running.items():
        output = process.communicate(timeout=400)[0]
        last = output.strip().splitlines()[-1:]
        lines.append(f"{name}: exit {process.returncode} {last}")
    pytest.fail("\n".join(lines))
