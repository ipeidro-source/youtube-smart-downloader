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
    window = tkinter.Tk()
    for _ in range(20):
        files = [window.tk.call("open", __file__) for _ in range(5)]
        for file in files:
            window.tk.call("close", file)
    window.update()
    window.destroy()
"""


@pytest.mark.skipif(sys.platform != "win32", reason="It looks for a failure of Windows")
def test_diagnostic(tmp_path: Path) -> None:
    conftest = (Path(__file__).parents[1] / "conftest.py").read_text("utf-8")
    running = {}
    for attempt in range(4):
        for name, fixture in {"plain": "", "fixed": ", tcl_output"}.items():
            folder = tmp_path / f"{name}{attempt}"
            folder.mkdir()
            (folder / "conftest.py").write_text(conftest, "utf-8")
            (folder / "test_window.py").write_text(PROGRAM.format(fixture=fixture), "utf-8")
            command = [sys.executable, "-m", "pytest", "-q", "--tb=line"]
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
        last = output[-1500:] if process.returncode else output.strip().splitlines()[-1:]
        lines.append(f"{name}: exit {process.returncode} {last}")
    pytest.fail("\n".join(lines))
