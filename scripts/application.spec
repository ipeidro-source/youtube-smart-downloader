# PyInstaller recipe of the three systems. Use it through scripts/build_application.py.
# One file on Windows and Linux. macOS needs a folder, the .app, to keep a valid signature.

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

from build_application import NAME, NOTICES, RESOURCES, RESULTS, ROOT, VERSION_FILE
from third_party import PROJECT, is_system_library, write_notices
from youtube_smart_downloader import platforms
from youtube_smart_downloader.app_update import ORIGIN_FILE
from youtube_smart_downloader.release_metadata import load_release_metadata

on_macos = platforms.system() == "macos"
metadata = load_release_metadata(ROOT)
data, binaries, hidden_imports = collect_all("customtkinter")
data += collect_data_files("youtube_smart_downloader") + copy_metadata(PROJECT)
if (RESOURCES / ORIGIN_FILE).exists():
    data.append((str(RESOURCES / ORIGIN_FILE), "."))

analysis = Analysis(
    [str(ROOT / "src/youtube_smart_downloader/__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=data,
    binaries=binaries,
    hiddenimports=hidden_imports,
)
if platforms.system() == "linux":
    analysis.binaries = [entry for entry in analysis.binaries if not is_system_library(entry)]
# The notices describe what has just been collected, so they cannot be written before.
write_notices([*analysis.pure, *analysis.binaries, *analysis.datas], ROOT, NOTICES)
analysis.datas += [(f"release-docs/{path.name}", str(path), "DATA") for path in NOTICES.iterdir()]

content = [analysis.binaries, analysis.datas]
icon = "assets/app-icon-source.png" if on_macos else (
    "src/youtube_smart_downloader/assets/app-icon.ico"
)
executable = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    *([] if on_macos else content),
    name=NAME,
    exclude_binaries=on_macos,
    console=False,
    icon=str(ROOT / icon),
    version=str(VERSION_FILE) if platforms.on_windows() else None,
)
if on_macos:
    BUNDLE(
        executable,
        *content,
        name=RESULTS["macos"],
        icon=str(ROOT / icon),
        version=metadata.version,
        bundle_identifier="io.github.ipeidro-source.youtube-smart-downloader",
        info_plist={
            "CFBundleDisplayName": metadata.product,
            "NSHumanReadableCopyright": metadata.copyright,
        },
    )
