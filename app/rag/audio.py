"""Audio helpers and RayuCode STT/TTS client for guest voice messages."""

from __future__ import annotations

import logging
import re
from pathlib import PurePath
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_MARKDOWN_MARKS_RE = re.compile(r"[*_`]+")
_BULLET_RE = re.compile(r"[•]+")
_LINE_DASH_RE = re.compile(r"^\s*(?:-\s*)+")
_WHITESPACE_RE = re.compile(r"\s+")
_NON_SPEECH_TAG_RE = re.compile(r"^\s*(?:\[[^\]]{1,40}\]|\([^\)]{1,40}\))\s*$")
_KHMER_SCRIPT_RE = re.compile(r"[\u1780-\u17ff\u19e0-\u19ff]")

_AUDIO_MIME_TYPES = {
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}


def clean_text_for_speech(text: str) -> str:
    """Strip Markdown noise for TTS while preserving Khmer and English text."""
    cleaned = _MARKDOWN_MARKS_RE.sub("", text or "")
    cleaned = _BULLET_RE.sub(" ", cleaned)
    lines = [_LINE_DASH_RE.sub("", line).strip() for line in cleaned.splitlines()]
    collapsed = " ".join(line for line in lines if line)
    return _WHITESPACE_RE.sub(" ", collapsed).strip()


def guess_audio_mime(filename: str) -> str:
    """Map an audio filename extension to its MIME type."""
    suffix = PurePath(filename or "").suffix.lower()
    return _AUDIO_MIME_TYPES.get(suffix, "application/octet-stream")


def is_non_speech_transcript(text: str) -> bool:
    """Return True for blank text or a lone ``[tone]``-style non-speech marker."""
    stripped = (text or "").strip()
    return not stripped or bool(_NON_SPEECH_TAG_RE.fullmatch(stripped))


def is_khmer_script(text: str) -> bool:
    """Return True if text contains Khmer script characters."""
    return bool(_KHMER_SCRIPT_RE.search(text or ""))


class RayuCodeAudioClient:
    """Thin async wrapper around the RayuCode STT and TTS endpoints."""

    def __init__(self, settings: Any, client: httpx.AsyncClient | None = None) -> None:
        self.base_url = str(settings.rayucode_base_url).rstrip("/")
        api_key = settings.rayucode_api_key
        self.api_key = (
            api_key.get_secret_value()
            if hasattr(api_key, "get_secret_value")
            else str(api_key)
        )
        self.stt_model = (getattr(settings, "rayucode_stt_model", "") or "").strip()
        self.tts_model = (getattr(settings, "rayucode_tts_model", "") or "").strip()
        self.tts_voice = (getattr(settings, "rayucode_tts_voice", "") or "").strip()
        self.timeout = float(getattr(settings, "rayucode_timeout_seconds", 45.0))
        self._client = client
        self._owns_client = client is None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.ogg",
        language: str | None = None,
    ) -> str:
        if not self.stt_model:
            raise RuntimeError("Speech-to-text disabled: RAYUCODE_STT_MODEL is not set")
        if not audio_bytes:
            raise ValueError("audio_bytes must not be empty")

        data = {"model": self.stt_model}
        if language:
            data["language"] = language

        response = await self._get_client().post(
            f"{self.base_url}/audio/transcriptions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            files={"file": (filename, audio_bytes, guess_audio_mime(filename))},
            data=data,
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"STT request failed ({response.status_code}): {response.text[:300]}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                f"STT returned non-JSON response ({response.status_code}): {response.text[:300]}"
            ) from exc
        if not isinstance(payload, dict):
            raise RuntimeError(
                f"STT returned unexpected JSON payload: {type(payload).__name__}"
            )
        return str(payload.get("text", "")).strip()

    async def synthesize(self, text: str, response_format: str = "opus") -> bytes | None:
        if not self.tts_model:
            return None
        speech_text = clean_text_for_speech(text)
        if not speech_text:
            return None
        # rayu-tts voices (nova, alloy, etc.) are English-based Piper voices and
        # cannot read Khmer script. Return None so handle_voice sends a text reply.
        if self.tts_model.startswith("rayu-tts") and is_khmer_script(speech_text):
            logger.info("Skipping rayu-tts synthesis for Khmer text; replying with text only.")
            return None

        payload: dict[str, Any] = {
            "model": self.tts_model,
            "input": speech_text,
            "response_format": response_format,
        }
        if self.tts_voice:
            payload["voice"] = self.tts_voice

        try:
            response = await self._get_client().post(
                f"{self.base_url}/audio/speech",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
        except httpx.HTTPError as exc:
            logger.warning("TTS request failed for model %s: %s", self.tts_model, exc)
            return None

        if response.status_code != 200:
            logger.warning(
                "TTS request failed (%s): %s", response.status_code, response.text[:300]
            )
            return None
        if not response.content:
            logger.warning("TTS request returned an empty audio body")
            return None
        return response.content

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
