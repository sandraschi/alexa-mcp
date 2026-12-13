"""Which language Alexa is spoken to and heard in.

Alexa+ can be switched between languages in the Alexa app, so the language is both a setting and a per-call
choice. ``ALEXA_LOCALE`` (default ``en-US``) is the standing choice: it picks the edge-tts voice and the whisper
language together. Tools take an optional ``locale`` (``ja-JP``, ``ja``, ``de_at`` ...) that wins for that call.
``ALEXA_TTS_VOICE`` and ``ALEXA_STT_LANGUAGE`` (``auto`` lets whisper guess) fine-tune the standing choice only;
a voice passed to a tool overrides everything. ``ALEXA_WHISPER_MODEL`` fixes the model size; without it English
uses ``base`` and other languages ``small``, because short replies in Japanese or German need the larger model.
"""

import os

DEFAULT_LOCALE = "en-US"

# One clear neural voice per Alexa locale (edge-tts names, checked against the live voice list 2026-12-13).
VOICES: dict[str, str] = {
    "de-AT": "de-AT-IngridNeural",
    "de-DE": "de-DE-TanjaNeural",
    "de-CH": "de-CH-LeniNeural",
    "en-US": "en-US-AriaNeural",
    "en-GB": "en-GB-SoniaNeural",
    "en-AU": "en-AU-NatashaNeural",
    "en-CA": "en-CA-ClaraNeural",
    "en-IN": "en-IN-NeerjaNeural",
    "es-ES": "es-ES-ElviraNeural",
    "es-MX": "es-MX-DaliaNeural",
    "fr-FR": "fr-FR-YvetteNeural",
    "fr-CA": "fr-CA-SylvieNeural",
    "it-IT": "it-IT-ElsaNeural",
    "pt-BR": "pt-BR-FranciscaNeural",
    "ja-JP": "ja-JP-NanamiNeural",
}


def _language(locale: str) -> str:
    return locale.split("-")[0].lower()


def normalize_locale(value: str) -> str:
    """Turn ``ja``, ``ja_jp`` or ``JA-JP`` into a supported locale like ``ja-JP``; raise ValueError otherwise."""
    raw = value.strip().replace("_", "-")
    if not raw:
        raise ValueError("empty locale")
    parts = raw.split("-")
    language = parts[0].lower()
    if len(parts) > 1:
        exact = f"{language}-{parts[1].upper()}"
        if exact in VOICES:
            return exact
    for key in VOICES:
        if _language(key) == language:
            return key
    supported = ", ".join(sorted({_language(k) for k in VOICES}))
    raise ValueError(f"unsupported locale {value!r}; languages with a voice: {supported}")


def alexa_locale(locale: str | None = None) -> str:
    """Return the locale for this call: the given one, else ALEXA_LOCALE, else en-US."""
    if locale and locale.strip():
        return normalize_locale(locale)
    value = os.getenv("ALEXA_LOCALE", "").strip()
    return value or DEFAULT_LOCALE


def tts_voice(override: str | None = None, locale: str | None = None) -> str:
    """Voice for speaking to Alexa: the override, a per-call locale's voice, ALEXA_TTS_VOICE, the standing locale's."""
    if override and override.strip():
        return override.strip()
    if not (locale and locale.strip()):
        env = os.getenv("ALEXA_TTS_VOICE", "").strip()
        if env:
            return env
    current = alexa_locale(locale)
    if current in VOICES:
        return VOICES[current]
    for key, voice in VOICES.items():
        if _language(key) == _language(current):
            return voice
    return VOICES[DEFAULT_LOCALE]


def stt_language(locale: str | None = None) -> str | None:
    """Language code for whisper (``ja``), or None to let whisper detect it."""
    if locale and locale.strip():
        return _language(alexa_locale(locale))
    env = os.getenv("ALEXA_STT_LANGUAGE", "").strip().lower()
    if env == "auto":
        return None
    if env:
        return env
    return _language(alexa_locale()) or None


def whisper_model(locale: str | None = None) -> str:
    """Whisper model size: ALEXA_WHISPER_MODEL, else base for English and small for other languages."""
    env = os.getenv("ALEXA_WHISPER_MODEL", "").strip()
    if env:
        return env
    language = stt_language(locale) or _language(alexa_locale(locale))
    return "base" if language == "en" else "small"
