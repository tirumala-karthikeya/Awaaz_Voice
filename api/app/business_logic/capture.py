"""Voice notes and photos -> report fields, for the person to check before saving.

Nothing is stored here: audio and images are read in memory and dropped.
The caller (routes/capture.py) returns the transcript and the flow state;
the report is saved later through POST /submissions like any other.
"""
from __future__ import annotations

from app.business_logic import extraction
from app.services import audio as audio_svc
from app.services import speech

MAX_AUDIO_BYTES = 10 * 1024 * 1024        # about 10 minutes of browser opus
MAX_AUDIO_SECONDS = 5 * 60
MIN_AUDIO_SECONDS = 0.7
MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")


class CaptureError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def wav_seconds(wav: bytes) -> float:
    # ffmpeg writing to a pipe cannot fill in the WAV header's length, so count samples: 16 kHz, 16-bit, mono.
    return max(len(wav) - 44, 0) / (16000 * 2)


def hear(audio: bytes, language: str) -> str:
    """Recording -> text, with the provider routed for this language."""
    if not audio:
        raise CaptureError(422, "The recording is empty. Record again.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise CaptureError(413, "That recording is too large. Keep a voice note under 5 minutes.")
    try:
        wav = audio_svc.to_wav_16k_mono(audio)
    except RuntimeError as e:
        raise CaptureError(422, "Awaaz could not read that recording. Record again.") from e
    seconds = wav_seconds(wav)
    if seconds > MAX_AUDIO_SECONDS:
        raise CaptureError(413, "That recording is longer than 5 minutes. Record a shorter note.")
    if seconds < MIN_AUDIO_SECONDS:
        raise CaptureError(422, "That recording is too short. Hold the button and speak.")
    text = speech.transcribe(wav, language).strip()
    if not text:
        raise CaptureError(422, "Awaaz could not hear any words. Speak closer to the phone and try again.")
    return text


def read_voice(template: dict, audio: bytes, language: str, known: dict | None = None,
               asked: str | None = None) -> tuple[str, dict]:
    transcript = hear(audio, language)
    return transcript, extraction.extract(template, transcript, language, known, asked=asked)


def read_photo(template: dict, image: bytes, mime: str, language: str, known: dict | None = None) -> dict:
    if not image:
        raise CaptureError(422, "The photo is empty. Take it again.")
    if mime not in IMAGE_TYPES:
        raise CaptureError(415, "Send the photo as JPEG, PNG or WebP.")
    if len(image) > MAX_IMAGE_BYTES:
        raise CaptureError(413, "That photo is too large. Send one under 8 MB.")
    return extraction.extract_from_image(template, image, mime, language, known)
