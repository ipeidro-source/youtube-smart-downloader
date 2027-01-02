"""Temporary check of the FFmpeg builds for macOS arm64. It is removed before the review."""
import hashlib, json, os, subprocess, urllib.request
from pathlib import Path

WORK = Path(os.environ["RUNNER_TEMP"]) / "probe"
PNG = "https://raw.githubusercontent.com/ipeidro-source/youtube-smart-downloader/main/assets/app-icon-source.png"

def get(url):
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"]} if url.startswith("https://api.github.com/") else {}
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300).read()

def run(*cmd, tail=2500):
    env = {k: v for k, v in os.environ.items() if k != "GH_TOKEN"}
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", timeout=300, stdin=subprocess.DEVNULL, env=env)
    out = (r.stdout + r.stderr).strip()
    print(f"$ {' '.join(Path(str(c)).name if str(c).startswith('/') else str(c) for c in cmd)} -> {r.returncode}\n{out[-tail:]}", flush=True)
    return r

for repo in ("jauderho/ffmpeg4apple",):
    print(f"\n=================== {repo}")
    info = json.loads(get(f"https://api.github.com/repos/{repo}"))
    print({k: info.get(k) for k in ("description", "fork", "archived", "stargazers_count", "pushed_at", "created_at")}, (info.get("license") or {}).get("spdx_id"))
    releases = json.loads(get(f"https://api.github.com/repos/{repo}/releases?per_page=30"))
    for r in releases:
        print(r["tag_name"], r["published_at"], "pre" if r["prerelease"] else "stable", "immutable" if r.get("immutable") else "mutable", r["author"]["login"], len(r["assets"]), "updated:", max([a["updated_at"] for a in r["assets"]], default=""))
    for r in []:
        print("--- body", r["tag_name"]); print((r["body"] or "")[:2500])
        for a in r["assets"]:
            print("  ", a["name"], a["size"], a.get("digest"), a["download_count"])
    chosen = max(releases, key=lambda r: [int(x) for x in r["tag_name"].lstrip("n").replace("-", ".").split(".")])
    if not chosen:
        continue
    folder = WORK / repo.split("/")[0]; folder.mkdir(parents=True)
    for a in chosen["assets"]:
        n = a["name"].lower()
        if any(w in n for w in ("linux", "win-", "windows", "x64", "x86_64", "amd64")):
            continue
        data = get(a["browser_download_url"])
        (folder / a["name"]).write_bytes(data)
        print("downloaded", a["name"], "digest ok:", a.get("digest") == "sha256:" + hashlib.sha256(data).hexdigest())
        if a["size"] < 5000:
            print(data.decode(errors="replace"))
    for f in list(folder.iterdir()):
        if f.name.endswith((".zip", ".tar.gz", ".tar.xz", ".tgz")):
            run("/usr/bin/tar", "-xvf", f, "-C", folder)
    programs = {}
    for f in folder.rglob("*"):
        if f.is_file() and f.read_bytes()[:4] == b"\xcf\xfa\xed\xfe":
            f.chmod(0o755)
            for name in ("ffmpeg", "ffprobe"):
                if f.name.startswith(name): programs[name] = f
    print("programs", {k: v.name for k, v in programs.items()})
    for f in programs.values():
        run("/usr/bin/file", f); run("/usr/bin/otool", "-L", f); run("/usr/bin/vtool", "-show-build", f)
        run("/usr/bin/codesign", "-dv", f); run(f, "-version", tail=6000)
    if "ffmpeg" not in programs:
        continue
    ff = programs["ffmpeg"]
    run(ff, "-hide_banner", "-L")
    for kind, words in (("-protocols", ("https", "tls", "hls", "crypto")), ("-encoders", ("libx264", "aac", "srt", "mov_text", "libopus")), ("-muxers", ("matroska", "mp4", "ipod", "ogg", "opus", "srt")), ("-demuxers", ("hls", "dash", "mov", "matroska", "webvtt"))):
        out = subprocess.run([ff, "-hide_banner", kind], capture_output=True, text=True).stdout
        print(kind, sorted({w for w in words for l in out.splitlines() if w in l.replace(",", " ").split()}))
    out = folder / "out.mkv"
    for extra in ([], ["-tls_verify", "1"], ["-tls_verify", "1", "-ca_file", "/etc/ssl/cert.pem"]):
        run(ff, "-hide_banner", "-loglevel", "warning", *extra, "-i", PNG, "-f", "null", "-")
    run(ff, "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240", "-f", "lavfi", "-i", "sine=d=3", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", out)
    if "ffprobe" in programs:
        run(programs["ffprobe"], "-v", "error", "-show_entries", "stream=codec_name:format=duration", "-of", "json", out)
        run(programs["ffprobe"], "-v", "error", "-show_entries", "stream=codec_name,width", "-of", "json", PNG)
    for name, f in programs.items():
        link = WORK / name; link.symlink_to(f)
    with open(os.environ["GITHUB_PATH"], "a") as s:
        s.write(f"{WORK}\n")
