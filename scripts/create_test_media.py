"""Create again the synthetic media that the integration tests use. It needs FFmpeg in PATH."""

import subprocess
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "tests/media"
SECONDS = "3"
TONES = {"es": "440", "en": "880"}


def ffmpeg(*arguments: str) -> None:
    """Run FFmpeg in the folder of the media, replacing the file."""
    command = ["ffmpeg", "-v", "error", "-y", *arguments]
    subprocess.run(command, cwd=FOLDER, check=True)


def pattern(size: str, *output: str) -> None:
    """Create a video with a test pattern."""
    ffmpeg("-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24", "-t", SECONDS, *output)


def tone(language: str, *output: str) -> None:
    """Create an audio with the tone of a language."""
    source = f"sine=frequency={TONES[language]}"
    ffmpeg("-f", "lavfi", "-i", source, "-t", SECONDS, *output)


def main() -> None:
    """Write every file, or exit with the error of FFmpeg."""
    FOLDER.mkdir(exist_ok=True)
    h264 = ("-c:v", "libx264", "-preset", "ultrafast")
    pattern("640x360", *h264, "-g", "12", "video.mp4")
    for language in TONES:
        tone(language, "-c:a", "aac", f"{language}.m4a")
        # With its own labels, which the application must not keep.
        labels = ("-metadata", "title=Source", "-metadata:s:a:0", "title=Source track")
        ffmpeg("-i", f"{language}.m4a", "-c:a", "libopus", *labels, f"{language}.webm")
    # Codecs that MP4 does not accept.
    pattern("160x120", "-c:v", "libvpx", "video-vp8.webm")
    tone("es", "-c:a", "libvorbis", "es-vorbis.ogg")
    # FFmpeg can guess missing timestamps unless the frames are reordered (B-frames).
    ffmpeg("-i", "video.mp4", *h264, "-bf", "2", "-f", "mpegts", "video-reordered.ts")


if __name__ == "__main__":
    main()
