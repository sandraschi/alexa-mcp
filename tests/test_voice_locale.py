"""Tests for alexa_mcp.voice_locale: one setting picks the voice and the transcription language."""

import pytest

from alexa_mcp import voice_locale as vl


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test from an unset environment."""
    for name in ("ALEXA_LOCALE", "ALEXA_TTS_VOICE", "ALEXA_STT_LANGUAGE", "ALEXA_WHISPER_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_default_is_us_english() -> None:
    assert vl.alexa_locale() == "en-US"
    assert vl.tts_voice() == "en-US-AriaNeural"
    assert vl.stt_language() == "en"


def test_austrian_alexa_gets_austrian_voice_and_german_transcription(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_LOCALE", "de-AT")
    assert vl.tts_voice() == "de-AT-IngridNeural"
    assert vl.stt_language() == "de"


def test_unknown_region_falls_back_to_the_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_LOCALE", "de-LU")
    assert vl.tts_voice().startswith("de-")


def test_overrides_win_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_LOCALE", "de-AT")
    monkeypatch.setenv("ALEXA_TTS_VOICE", "de-DE-TanjaNeural")
    assert vl.tts_voice() == "de-DE-TanjaNeural"
    assert vl.tts_voice("en-GB-SoniaNeural") == "en-GB-SoniaNeural"


def test_auto_lets_whisper_detect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_LOCALE", "de-AT")
    monkeypatch.setenv("ALEXA_STT_LANGUAGE", "auto")
    assert vl.stt_language() is None


def test_whisper_model_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    assert vl.whisper_model() == "base"
    monkeypatch.setenv("ALEXA_WHISPER_MODEL", "small")
    assert vl.whisper_model() == "small"
