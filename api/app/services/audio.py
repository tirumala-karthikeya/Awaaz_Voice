"""Browser recordings arrive as webm/opus (Android Chrome) or mp4/aac
(iPhone Safari). Every STT provider accepts 16 kHz mono WAV, so convert once.
Needs ffmpeg on PATH (installed in the API Docker image).
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def to_wav_16k_mono(audio: bytes) -> bytes:
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is not installed")
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
        input=audio,
        capture_output=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.decode(errors='ignore')[:300]}")
    return proc.stdout


def to_mp3_mono(audio: bytes) -> bytes:
    """A small MP3 (mono, 32 kbit/s: about 240 KB a minute) for playing back a voice note.

    Browser recordings (webm) carry no duration, so players cannot show the length or seek."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is not installed")
    # Written to a file, not a pipe, so ffmpeg can go back and fill in the length header (Xing).
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "note.mp3"
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "22050",
             "-c:a", "libmp3lame", "-b:a", "32k", "-y", str(out)],
            input=audio,
            capture_output=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0 or not out.exists() or not out.stat().st_size:
            raise RuntimeError(f"ffmpeg failed: {proc.stderr.decode(errors='ignore')[:300]}")
        return out.read_bytes()


def duration_seconds(wav: bytes) -> float:
    """Duration of a 16-bit PCM WAV (as produced above)."""
    import io
    import wave

    with wave.open(io.BytesIO(wav)) as w:
        return w.getnframes() / float(w.getframerate())
