"""Temporary: temporal ranges over HTTPS with FFmpeg 9.1, and the download of FFmpeg by the application."""
import hashlib, os, subprocess, sys, tarfile, urllib.request
from pathlib import Path

WORK = Path(os.environ["RUNNER_TEMP"]) / "ranges"; WORK.mkdir()
VIDEO = "https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/bottle-detection.mp4"
SELF_SIGNED = "https://self-signed.badssl.com/"

def fetch(url):
    target = WORK / url.rsplit("/", 1)[1]; urllib.request.urlretrieve(url, target); return target

if sys.platform == "win32":
    from youtube_smart_downloader.managed_tools import extract
    from youtube_smart_downloader.tool_releases import ReleaseCatalog, ReleaseClient, DOWNLOAD_LIMIT_BYTES
    from youtube_smart_downloader.tool_source import FFMPEG_DISTRIBUTION, DENO_DISTRIBUTION, YT_DLP_DISTRIBUTION
    client = ReleaseClient(lambda: None); catalog = ReleaseCatalog(client, WORK / "cache.json")
    for d in (YT_DLP_DISTRIBUTION, DENO_DISTRIBUTION, FFMPEG_DISTRIBUTION):
        print("app offers", catalog.required(d).title, catalog.required(d).tag, catalog.required(d).file)
    release = catalog.required(FFMPEG_DISTRIBUTION)
    archive = WORK / release.file
    with archive.open("wb") as stream:
        for chunk in client.read(release, release.file, DOWNLOAD_LIMIT_BYTES): stream.write(chunk)
    print("app download verified:", hashlib.sha256(archive.read_bytes()).hexdigest() == client.expected_sha256(release))
    folder = WORK / "app"; folder.mkdir(); extract(archive, FFMPEG_DISTRIBUTION, folder)
    programs = {"app copy": next(folder.rglob("ffmpeg.exe"))}
else:
    if sys.platform == "darwin":
        names = [f"https://github.com/jauderho/ffmpeg4apple/releases/download/{v}/ffmpeg-{v}-macos-arm64.tar.gz" for v in ("8.1.4", "9.1")]
    else:
        names = ["https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/ffmpeg-n9.1-latest-linux64-gpl-9.1.tar.xz"]
    programs = {}
    for name in names:
        archive = fetch(name); folder = WORK / (archive.name + ".d"); folder.mkdir()
        with tarfile.open(archive) as t: t.extractall(folder, filter="data")
        for p in [p for p in folder.rglob("ff*") if p.is_file() and os.access(p, os.X_OK) and p.name.startswith(("ffmpeg", "ffprobe"))]:
            p.rename(folder / p.name.split("-")[0])
        programs[archive.name] = folder / "ffmpeg"

def attempt(label, command, env):
    r = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=100, env={**os.environ, **env}, stdin=subprocess.DEVNULL)
    lines = [l for l in (r.stdout + r.stderr).splitlines() if "certificate" in l.lower() or "ERROR" in l]
    print(f"  {label:<46} {'OK' if r.returncode == 0 else 'FAIL'} {lines[0][:140] if lines and r.returncode else ''}", flush=True)
    return r.returncode == 0

for name, ffmpeg in programs.items():
    print("==", name, subprocess.run([ffmpeg, "-version"], capture_output=True, text=True).stdout.splitlines()[0])
    for env in ({}, {"SSL_CERT_FILE": "/etc/ssl/cert.pem"}) if sys.platform == "darwin" else ({},):
        tag = " + SSL_CERT_FILE" if env else ""
        out = WORK / f"{abs(hash(name + tag))}.mp4"
        attempt("ffmpeg reads HTTPS" + tag, [ffmpeg, "-v", "error", "-i", VIDEO, "-t", "1", "-f", "null", "-"], env)
        attempt("ffmpeg, self-signed (it must FAIL)" + tag, [ffmpeg, "-v", "error", "-i", SELF_SIGNED, "-f", "null", "-"], env)
        if attempt("range started by yt-dlp" + tag, [sys.executable, "-m", "yt_dlp", "--verbose", "--ignore-config", "--ffmpeg-location", str(ffmpeg), "--download-sections", "*1-3", "-o", str(out), VIDEO], env):
            probe = ffmpeg.with_name("ffprobe" + ffmpeg.suffix)
            print("    duration", subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip())
