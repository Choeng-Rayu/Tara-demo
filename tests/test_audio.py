"""Tests for the voice pipeline: audio client, voice handler and start text budget."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from telegram.error import BadRequest

from app.bot import handlers
from app.bot.handlers import (
    LISTENING_VOICE_TEXT,
    START_TEXT,
    VOICE_ERROR_TEXT,
    VOICE_TOO_LONG_TEXT,
    handle_voice,
)
from app.rag.audio import (
    RayuCodeAudioClient,
    clean_text_for_speech,
    is_khmer_script,
    is_non_speech_transcript,
)

# ---------------------------------------------------------------------------
# clean_text_for_speech
# ---------------------------------------------------------------------------


def test_clean_text_for_speech_strips_markdown_and_bullets() -> None:
    raw = "**Welcome** to Tara Angkor!\n- Rooms: 50 USD\n• Spa: open `8am`\n"
    cleaned = clean_text_for_speech(raw)

    assert cleaned == "Welcome to Tara Angkor! Rooms: 50 USD Spa: open 8am"
    assert "*" not in cleaned
    assert "`" not in cleaned
    assert "-" not in cleaned


def test_clean_text_for_speech_preserves_khmer_and_english() -> None:
    raw = "**បន្ទប់** Deluxe Room _មាន_ ទំហំ ៣២ ម៉ែត្រការ៉េ"
    cleaned = clean_text_for_speech(raw)

    assert "បន្ទប់" in cleaned
    assert "Deluxe Room" in cleaned
    assert "៣២" in cleaned
    assert "**" not in cleaned
    assert "_" not in cleaned


def test_clean_text_for_speech_handles_empty_input() -> None:
    assert clean_text_for_speech("") == ""
    assert clean_text_for_speech("   \n\n•  ") == ""


# ---------------------------------------------------------------------------
# is_non_speech_transcript
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["", "   ", "[tone]", "[tone de sonnerie]", "(silence)", "[music]", "[noise]"],
)
def test_is_non_speech_transcript_detects_non_speech(text: str) -> None:
    assert is_non_speech_transcript(text) is True


@pytest.mark.parametrize(
    "text",
    ["hello", "សួស្តី", "hello [laughs]", "[tone] hello"],
)
def test_is_non_speech_transcript_keeps_speech(text: str) -> None:
    assert is_non_speech_transcript(text) is False


# ---------------------------------------------------------------------------
# RayuCodeAudioClient.transcribe
# ---------------------------------------------------------------------------


def _audio_settings(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "rayucode_base_url": "https://gateway.example/v1",
        "rayucode_api_key": SecretStr("test-key"),
        "rayucode_stt_model": "rayu-stt",
        "rayucode_tts_model": "rayu-tts",
        "rayucode_tts_voice": "nova",
        "rayucode_timeout_seconds": 5.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _client(handler, settings: SimpleNamespace | None = None) -> RayuCodeAudioClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    return RayuCodeAudioClient(settings or _audio_settings(), client=http_client)


async def test_transcribe_sends_multipart_file_and_auto_language() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["content_type"] = request.headers.get("content-type", "")
        captured["body"] = request.read()
        return httpx.Response(200, json={"text": " What time is breakfast? "})

    client = _client(handler)
    transcript = await client.transcribe(b"OggS-audio", filename="voice.ogg")

    assert transcript == "What time is breakfast?"
    assert captured["url"].endswith("/audio/transcriptions")
    assert captured["auth"] == "Bearer test-key"
    assert captured["content_type"].startswith("multipart/form-data")
    body = captured["body"]
    assert b'name="file"' in body
    assert b"voice.ogg" in body
    assert b'name="model"' in body
    assert b"rayu-stt" in body
    assert b'name="language"' not in body


async def test_transcribe_raises_clean_error_on_non_200() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="upstream exploded")

    client = _client(handler)

    with pytest.raises(RuntimeError) as excinfo:
        await client.transcribe(b"audio-bytes", filename="voice.ogg")

    message = str(excinfo.value)
    assert "500" in message
    assert "upstream exploded" in message


async def test_transcribe_rejects_empty_audio_bytes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("no request should be sent for empty audio")

    client = _client(handler)

    with pytest.raises(ValueError):
        await client.transcribe(b"", filename="voice.ogg")


async def test_transcribe_requires_stt_model() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("no request should be sent without an STT model")

    client = _client(handler, _audio_settings(rayucode_stt_model=""))

    with pytest.raises(RuntimeError, match="RAYUCODE_STT_MODEL"):
        await client.transcribe(b"audio-bytes")


# ---------------------------------------------------------------------------
# Model defaults and Khmer TTS safety
# ---------------------------------------------------------------------------


def test_settings_default_models_are_rayucode_models() -> None:
    from app.config import Settings

    assert Settings.model_fields["rayucode_stt_model"].default == "rayu-stt"
    assert Settings.model_fields["rayucode_tts_model"].default == "rayu-tts"
    assert Settings.model_fields["rayucode_tts_voice"].default == "nova"


def test_is_khmer_script_detects_khmer_and_ignores_english() -> None:
    assert is_khmer_script("សួស្តី") is True
    assert is_khmer_script("Breakfast 6am នៅទីនេះ") is True
    assert is_khmer_script("Breakfast is served from 6am") is False
    assert is_khmer_script("") is False


async def test_synthesize_skips_khmer_text_for_rayu_tts_without_calling_api() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        calls.append(request)
        return httpx.Response(200, content=b"audio")

    client = _client(handler, _audio_settings(rayucode_tts_model="rayu-tts"))
    assert await client.synthesize("**សួស្តី** សូមស្វាគមន៍មកកាន់ភោជនីយដ្ឋាន") is None
    assert calls == []


async def test_synthesize_still_sends_english_text_for_rayu_tts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"opus-audio")

    client = _client(handler, _audio_settings(rayucode_tts_model="rayu-tts"))
    assert await client.synthesize("Breakfast is served until 10:00 AM.") == b"opus-audio"


async def test_transcribe_raises_runtime_error_on_non_json_200() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>gateway login</html>")

    client = _client(handler)

    with pytest.raises(RuntimeError) as excinfo:
        await client.transcribe(b"audio-bytes", filename="voice.ogg")

    message = str(excinfo.value)
    assert "non-JSON" in message
    assert "200" in message


# ---------------------------------------------------------------------------
# RayuCodeAudioClient.synthesize
# ---------------------------------------------------------------------------


async def test_synthesize_returns_none_when_tts_model_empty() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, content=b"audio")

    client = _client(handler, _audio_settings(rayucode_tts_model=""))
    result = await client.synthesize("Hello there")

    assert result is None
    assert calls == []


async def test_synthesize_returns_audio_bytes_on_200() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = request.content.decode("utf-8")
        return httpx.Response(200, content=b"OpusAudioBytes")

    client = _client(handler, _audio_settings(rayucode_tts_model="rayu-tts"))
    result = await client.synthesize("**Welcome** to Tara", response_format="opus")

    assert result == b"OpusAudioBytes"
    assert captured["url"].endswith("/audio/speech")
    assert "rayu-tts" in captured["json"]
    assert "Welcome" in captured["json"]
    assert "star" not in captured["json"]


@pytest.mark.parametrize("status_code", [403, 500])
async def test_synthesize_returns_none_on_error_status(status_code: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text="nope")

    client = _client(handler, _audio_settings(rayucode_tts_model="rayu-tts"))
    assert await client.synthesize("Hello") is None


# ---------------------------------------------------------------------------
# handle_voice
# ---------------------------------------------------------------------------


class _FakeTelegramFile:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    async def download_as_bytearray(self) -> bytearray:
        return bytearray(self._payload)


class _FakeMedia:
    def __init__(
        self,
        duration: int | None = 5,
        file_name: str | None = None,
        file_size: int | None = None,
    ) -> None:
        self.duration = duration
        self.file_name = file_name
        self.file_size = file_size
        self.file = _FakeTelegramFile(b"audio-bytes")

    async def get_file(self) -> _FakeTelegramFile:
        return self.file


class _FakeStatusMessage:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.deleted = False

    async def delete(self) -> None:
        self.deleted = True
        self.events.append("status_deleted")


class _FakeMessage:
    def __init__(self, events: list[str], voice: _FakeMedia | None = None) -> None:
        self.events = events
        self.voice = voice
        self.audio = None
        self.status = _FakeStatusMessage(events)
        self.text_replies: list[str] = []
        self.voice_replies: list[dict[str, Any]] = []
        self.fail_voice_caption = False
        self.fail_voice_always = False

    async def reply_text(self, text: str, **kwargs: Any) -> _FakeStatusMessage:
        self.events.append(f"text:{text}")
        if text == LISTENING_VOICE_TEXT:
            return self.status
        self.text_replies.append(text)
        return _FakeStatusMessage(self.events)

    async def reply_voice(self, **kwargs: Any) -> None:
        caption = kwargs.get("caption")
        if self.fail_voice_always:
            raise BadRequest("Voice_messages_forbidden")
        if self.fail_voice_caption and caption:
            raise BadRequest("caption is too long")
        self.events.append("reply_voice")
        self.voice_replies.append(kwargs)


class _FakeAudioClient:
    def __init__(
        self,
        events: list[str],
        *,
        transcript: str = "What time is breakfast?",
        speech: bytes | None = b"speech-bytes",
        tts_model: str = "rayu-tts",
        fail_transcribe: bool = False,
    ) -> None:
        self.events = events
        self.transcript = transcript
        self.speech = speech
        self.tts_model = tts_model
        self.stt_model = "rayu-stt"
        self.fail_transcribe = fail_transcribe
        self.transcribe_calls: list[dict[str, Any]] = []
        self.synthesize_calls: list[dict[str, Any]] = []

    async def transcribe(
        self, audio_bytes: bytes, filename: str = "voice.ogg", language: str | None = None
    ) -> str:
        self.events.append("transcribe")
        self.transcribe_calls.append(
            {"audio_bytes": audio_bytes, "filename": filename, "language": language}
        )
        if self.fail_transcribe:
            raise RuntimeError("stt boom")
        return self.transcript

    async def synthesize(self, text: str, response_format: str = "opus") -> bytes | None:
        self.events.append("synthesize")
        self.synthesize_calls.append({"text": text, "response_format": response_format})
        return self.speech

    async def close(self) -> None:  # pragma: no cover - lifecycle helper
        self.events.append("audio_closed")


class _FakeRagService:
    def __init__(
        self,
        events: list[str],
        answer: str = "Breakfast is served from 6:00 to 10:00.",
    ) -> None:
        self.events = events
        self.answer_text = answer
        self.calls: list[tuple[int, int, str]] = []

    async def answer(self, user_id: int, chat_id: int, question: str):
        self.events.append("rag")
        self.calls.append((user_id, chat_id, question))
        return SimpleNamespace(answer=self.answer_text, sources=["Breakfast FAQ"])


class _FakeBot:
    async def send_chat_action(self, **kwargs: Any) -> None:  # pragma: no cover
        return None


class _FakeApplication:
    def __init__(self, bot_data: dict[str, Any]) -> None:
        self.bot_data = bot_data
        self.bot = _FakeBot()


class _FakeContext:
    def __init__(self, bot_data: dict[str, Any]) -> None:
        self.application = _FakeApplication(bot_data)


class _FakeUser:
    def __init__(self, user_id: int = 42) -> None:
        self.id = user_id


class _FakeChat:
    def __init__(self, chat_id: int = 99) -> None:
        self.id = chat_id


class _FakeUpdate:
    def __init__(self, message: _FakeMessage, user: _FakeUser, chat: _FakeChat) -> None:
        self.effective_message = message
        self.effective_user = user
        self.effective_chat = chat


def _voice_settings(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "voice_enabled": True,
        "voice_max_duration_seconds": 120,
        "show_sources": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _build_context(
    events: list[str],
    *,
    audio_client: _FakeAudioClient | None = None,
    rag_service: _FakeRagService | None = None,
    settings: SimpleNamespace | None = None,
) -> tuple[_FakeContext, _FakeAudioClient, _FakeRagService]:
    audio = audio_client or _FakeAudioClient(events)
    rag = rag_service or _FakeRagService(events)
    bot_data: dict[str, Any] = {
        "settings": settings if settings is not None else _voice_settings(),
        "audio_client": audio,
        "rag_service": rag,
        "rate_limiter": handlers.SlidingWindowRateLimiter(max_requests=50),
    }
    return _FakeContext(bot_data), audio, rag


def _build_update(
    events: list[str], media: _FakeMedia | None = None
) -> tuple[_FakeUpdate, _FakeMessage]:
    message = _FakeMessage(events, voice=media or _FakeMedia())
    return _FakeUpdate(message, _FakeUser(), _FakeChat()), message


async def test_handle_voice_sends_listening_then_replies_with_voice() -> None:
    events: list[str] = []
    context, audio, rag = _build_context(events)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert events.index(f"text:{LISTENING_VOICE_TEXT}") < events.index("transcribe")
    assert events.index("transcribe") < events.index("status_deleted")
    assert "rag" in events
    assert "synthesize" in events
    assert rag.calls == [(42, 99, "What time is breakfast?")]
    assert len(message.voice_replies) == 1
    assert message.voice_replies[0]["parse_mode"] == handlers.ParseMode.HTML
    assert "Breakfast is served" in message.voice_replies[0]["caption"]
    assert "What time is breakfast?" not in message.voice_replies[0]["caption"]
    assert "🎙️" not in message.voice_replies[0]["caption"]
    assert message.status.deleted is True
    assert message.text_replies == []


async def test_handle_voice_falls_back_to_text_without_transcript_when_tts_is_none() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, speech=None)
    context, _, _ = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.voice_replies == []
    assert message.text_replies == ["Breakfast is served from 6:00 to 10:00."]
    assert message.status.deleted is True


async def test_handle_voice_skips_tts_when_no_tts_model_configured() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, speech=b"unused", tts_model="")
    context, _, _ = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert audio.synthesize_calls == []
    assert message.voice_replies == []
    assert len(message.text_replies) == 1


async def test_handle_voice_deletes_status_message_when_stt_raises() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, fail_transcribe=True)
    context, _, _ = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.status.deleted is True
    assert events.index(f"text:{VOICE_ERROR_TEXT}") < events.index("status_deleted")
    assert message.text_replies == [VOICE_ERROR_TEXT]
    assert message.voice_replies == []


async def test_handle_voice_rejects_overlong_voice_message() -> None:
    events: list[str] = []
    settings = _voice_settings(voice_max_duration_seconds=30)
    context, audio, rag = _build_context(events, settings=settings)
    update, message = _build_update(events, media=_FakeMedia(duration=45))

    await handle_voice(update, context)

    expected = VOICE_TOO_LONG_TEXT.format(max_seconds=30)
    assert message.text_replies == [expected]
    assert audio.transcribe_calls == []
    assert rag.calls == []
    assert LISTENING_VOICE_TEXT not in events


async def test_handle_voice_handles_empty_transcript_with_unclear_prompt() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, transcript="   ")
    context, _, rag = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.text_replies == [handlers.VOICE_UNCLEAR_TEXT]
    assert rag.calls == []
    assert message.status.deleted is True


async def test_handle_voice_respects_disabled_flag() -> None:
    events: list[str] = []
    settings = _voice_settings(voice_enabled=False)
    context, audio, _ = _build_context(events, settings=settings)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.text_replies == [handlers.VOICE_DISABLED_TEXT]
    assert audio.transcribe_calls == []


async def test_handle_voice_caption_rejection_still_sends_text() -> None:
    events: list[str] = []
    context, _, _ = _build_context(events)
    update, message = _build_update(events)
    message.fail_voice_caption = True

    await handle_voice(update, context)

    assert len(message.voice_replies) == 1
    assert "caption" not in message.voice_replies[0]
    assert len(message.text_replies) == 1
    assert "Breakfast is served" in message.text_replies[0]


async def test_handle_voice_attaches_booking_button_for_booking_question() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, transcript="I want to book a room for 2 nights")
    rag = _FakeRagService(events, answer="Deluxe rooms are available from 50 USD per night.")
    context, _, _ = _build_context(events, audio_client=audio, rag_service=rag)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.voice_replies[0]["reply_markup"] is not None


async def test_handle_voice_rejects_blank_stt_model_without_listening() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events)
    audio.stt_model = ""
    context, _, _ = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.text_replies == [handlers.VOICE_DISABLED_TEXT]
    assert LISTENING_VOICE_TEXT not in events
    assert audio.transcribe_calls == []


async def test_handle_voice_rejects_oversized_audio_file() -> None:
    events: list[str] = []
    context, audio, rag = _build_context(events)
    update, message = _build_update(
        events, media=_FakeMedia(duration=5, file_size=21 * 1024 * 1024)
    )

    await handle_voice(update, context)

    assert message.text_replies == [handlers.VOICE_TOO_LARGE_TEXT]
    assert LISTENING_VOICE_TEXT not in events
    assert audio.transcribe_calls == []
    assert rag.calls == []


async def test_handle_voice_treats_non_speech_marker_as_unclear() -> None:
    events: list[str] = []
    audio = _FakeAudioClient(events, transcript="[tone de sonnerie]")
    context, _, rag = _build_context(events, audio_client=audio)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.text_replies == [handlers.VOICE_UNCLEAR_TEXT]
    assert rag.calls == []
    assert message.status.deleted is True


async def test_handle_voice_checks_html_caption_length_not_raw_answer() -> None:
    events: list[str] = []
    # 300 raw chars, but HTML-escaping each "&" to "&amp;" pushes the caption past 1024.
    raw_answer = "&" * 300
    assert len(raw_answer) <= 1024
    rag = _FakeRagService(events, answer=raw_answer)
    context, _, _ = _build_context(events, rag_service=rag)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert len(message.voice_replies) == 1
    assert "caption" not in message.voice_replies[0]
    assert len(message.text_replies) == 1


async def test_handle_voice_falls_back_to_text_without_transcript_when_voice_forbidden() -> None:
    events: list[str] = []
    context, _, _ = _build_context(events)
    update, message = _build_update(events)
    message.fail_voice_always = True

    await handle_voice(update, context)

    assert message.voice_replies == []
    assert message.text_replies == ["Breakfast is served from 6:00 to 10:00."]
    assert VOICE_ERROR_TEXT not in message.text_replies


async def test_handle_voice_khmer_text_fallback_omits_garbled_transcript() -> None:
    events: list[str] = []
    transcript = "សួសស្រី… បុព្ទរួម… 2ង៉ៃ"
    answer = (
        "អាហារពេលព្រឹកបម្រើនៅភោជនីយដ្ឋាន Tong Tara "
        "ពីម៉ោង 6:00 ដល់ម៉ោង 10:00 ជារៀងរាល់ថ្ងៃ។"
    )
    audio = _FakeAudioClient(events, transcript=transcript, speech=None)
    rag = _FakeRagService(events, answer=answer)
    context, _, _ = _build_context(events, audio_client=audio, rag_service=rag)
    update, message = _build_update(events)

    await handle_voice(update, context)

    assert message.voice_replies == []
    assert message.text_replies == [answer]
    assert rag.calls == [(42, 99, transcript)]


# ---------------------------------------------------------------------------
# Start text budget
# ---------------------------------------------------------------------------


def test_start_text_mentions_voice_and_fits_caption_limit() -> None:
    assert len(START_TEXT) <= 1024
    assert "voice" in START_TEXT.lower()
    assert "សំឡេង" in START_TEXT
