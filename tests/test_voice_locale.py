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
    assert vl.whisper_model() == "base"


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
    monkeypatch.setenv("ALEXA_WHISPER_MODEL", "medium")
    assert vl.whisper_model() == "medium"
    assert vl.whisper_model("ja-JP") == "medium"


def test_non_english_defaults_to_the_small_model(monkeypatch: pytest.MonkeyPatch) -> None:
    assert vl.whisper_model("ja-JP") == "small"
    monkeypatch.setenv("ALEXA_LOCALE", "de-AT")
    assert vl.whisper_model() == "small"
    assert vl.whisper_model("en-GB") == "base"


def test_a_per_call_locale_beats_the_standing_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    # standing choice German with a fixed German voice; this call is for Alexa switched to Japanese
    monkeypatch.setenv("ALEXA_LOCALE", "de-AT")
    monkeypatch.setenv("ALEXA_TTS_VOICE", "de-AT-JonasNeural")
    monkeypatch.setenv("ALEXA_STT_LANGUAGE", "de")
    assert vl.tts_voice(locale="ja-JP") == "ja-JP-NanamiNeural"
    assert vl.stt_language("ja-JP") == "ja"
    assert vl.tts_voice() == "de-AT-JonasNeural"
    assert vl.stt_language() == "de"


@pytest.mark.parametrize(
    ("given", "expected"), [("ja", "ja-JP"), ("ja_jp", "ja-JP"), ("EN-gb", "en-GB"), ("de", "de-AT")]
)
def test_locales_are_normalized(given: str, expected: str) -> None:
    assert vl.normalize_locale(given) == expected


def test_unsupported_locale_is_refused() -> None:
    with pytest.raises(ValueError, match="languages with a voice"):
        vl.normalize_locale("tlh-KL")
