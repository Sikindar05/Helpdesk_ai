"""Speech-to-text transcription using Groq's hosted Whisper API.

Uses ``whisper-large-v3-turbo`` via ``GROQ_API_KEY`` so no local Whisper
model weights are required inside Docker.

Includes silence / low-speech rejection via WAV RMS energy check and Whisper's
``verbose_json`` ``no_speech_prob`` score to prevent common hallucinations such
as returning "Thank you." on silent audio clips.
"""

import io
import logging
import math
import struct
import wave
from pathlib import Path

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# Practical cap for helpdesk voice queries (Groq API allows up to 100 MB).
MAX_AUDIO_BYTES = 25 * 1024 * 1024
NO_SPEECH_PROB_THRESHOLD = 0.75
MIN_WAV_RMS = 120.0  # Threshold for 16-bit PCM silence detection

ALLOWED_EXTENSIONS = {
    ".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4", ".mpeg", ".mpga"
}


class TranscriptionError(RuntimeError):
    """Raised when audio validation or Groq Whisper transcription fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _safe_filename(filename: str | None, content_type: str | None) -> str:
    """Normalize upload filename and ensure a Groq-supported audio extension."""
    ext = Path(filename or "recording.webm").suffix.lower()
    if ext in ALLOWED_EXTENSIONS:
        return f"voice_input{ext}"

    ct = (content_type or "").lower()
    if "wav" in ct:
        return "voice_input.wav"
    if "mpeg" in ct or "mp3" in ct:
        return "voice_input.mp3"
    if "ogg" in ct:
        return "voice_input.ogg"
    if "mp4" in ct or "m4a" in ct:
        return "voice_input.m4a"
    return "voice_input.webm"


def is_silent_wav(audio_bytes: bytes) -> bool:
    """Detect near-silent 16-bit PCM WAV uploads before calling Whisper."""
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            if wf.getsampwidth() != 2:
                return False
            frames = wf.readframes(wf.getnframes())
            if not frames:
                return True
            sample_count = len(frames) // 2
            samples = struct.unpack(f"<{sample_count}h", frames)
            mean_sq = sum(s * s for s in samples) / sample_count
            rms = math.sqrt(mean_sq)
            return rms < MIN_WAV_RMS
    except (wave.Error, struct.error, ValueError):
        return False


def _has_high_no_speech_probability(payload: dict) -> bool:
    """Check Whisper verbose_json segments for high no-speech probability."""
    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        return False
    probs = [
        float(seg["no_speech_prob"])
        for seg in segments
        if isinstance(seg, dict) and seg.get("no_speech_prob") is not None
    ]
    if not probs:
        return False
    avg_prob = sum(probs) / len(probs)
    return avg_prob >= NO_SPEECH_PROB_THRESHOLD


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str | None = "recording.webm",
    content_type: str | None = "audio/webm",
) -> str:
    """Transcribe uploaded audio bytes using Groq's ``whisper-large-v3-turbo`` API."""
    if not audio_bytes:
        raise TranscriptionError("No audio data was received. Please record again.", status_code=400)

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise TranscriptionError(
            "Audio recording is too large (maximum 25 MB). Please record a shorter message.",
            status_code=413,
        )

    safe_name = _safe_filename(filename, content_type)
    if safe_name.endswith(".wav") and is_silent_wav(audio_bytes):
        raise TranscriptionError(
            "No speech was detected in your recording. Please try speaking closer to the mic.",
            status_code=400,
        )

    settings = get_settings()
    if not settings.has_groq_api_key:
        raise TranscriptionError(
            "Speech-to-text is unavailable because GROQ_API_KEY is not configured.",
            status_code=503,
        )

    mime = content_type or "audio/webm"
    endpoint = f"{settings.groq_base_url.rstrip('/')}/audio/transcriptions"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"
                },
                data={
                    "model": settings.whisper_model,
                    "response_format": "verbose_json",
                },
                files={"file": (safe_name, audio_bytes, mime)},
            )
    except httpx.TimeoutException as exc:
        logger.warning("Groq Whisper API request timed out.")
        raise TranscriptionError(
            "Voice transcription timed out. Please try a shorter recording.",
            status_code=504,
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning("Groq Whisper network error: %s", type(exc).__name__)
        raise TranscriptionError(
            "Unable to reach the voice transcription service right now.",
            status_code=502,
        ) from exc

    if response.status_code == 401:
        raise TranscriptionError(
            "Voice transcription authentication failed. Verify GROQ_API_KEY.",
            status_code=502,
        )
    if response.status_code == 429:
        raise TranscriptionError(
            "Voice transcription is temporarily rate-limited. Please wait and retry.",
            status_code=429,
        )
    if response.status_code >= 400:
        logger.warning("Groq Whisper API returned HTTP %d", response.status_code)
        raise TranscriptionError(
            "Could not transcribe audio. Please speak clearly or type your question.",
            status_code=502,
        )

    payload = response.json()
    if _has_high_no_speech_probability(payload):
        raise TranscriptionError(
            "No clear speech was detected in your recording. Please try speaking again.",
            status_code=400,
        )

    transcript = str(payload.get("text", "")).strip()
    if not transcript:
        raise TranscriptionError(
            "No speech was detected in your recording. Please try speaking closer to the mic.",
            status_code=400,
        )
    return transcript
