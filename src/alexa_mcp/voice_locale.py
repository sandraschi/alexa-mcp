"""Which language Alexa is spoken to and heard in.

``ALEXA_LOCALE`` (default ``en-US``) picks the edge-tts voice and the whisper language together, so a German
Alexa+ (``de-AT``, ``de-DE``) gets German commands and German transcription. ``ALEXA_TTS_VOICE`` and
``ALEXA_STT_LANGUAGE`` (``auto`` lets whisper guess) override one side each, and a voice passed to a tool
overrides both for that call. ``ALEXA_WHISPER_MODEL`` picks the whisper model size (default ``base``).
"""

import os

DEFAULT_LOCALE = "en-US"

# One clear neural voice per Alexa locale (edge-tts names).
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


def alexa_locale() -> str:
    """Return the locale Alexa runs in, e.g. ``de-AT``."""
    value = os.getenv("ALEXA_LOCALE", "").strip()
    return value or DEFAULT_LOCALE


def tts_voice(override: str | None = None) -> str:
    """Voice for speaking to Alexa: the override, ALEXA_TTS_VOICE, then the locale's voice."""
    if override and override.strip():
        return override.strip()
    env = os.getenv("ALEXA_TTS_VOICE", "").strip()
    if env:
        return env
    locale = alexa_locale()
    if locale in VOICES:
        return VOICES[locale]
    language = locale.split("-")[0].lower()
    for key, voice in VOICES.items():
        if key.split("-")[0].lower() == language:
            return voice
    return VOICES[DEFAULT_LOCALE]


def stt_language() -> str | None:
    """Language code for whisper (``de``), or None to let whisper detect it."""
    env = os.getenv("ALEXA_STT_LANGUAGE", "").strip().lower()
    if env == "auto":
        return None
    if env:
        return env
    return alexa_locale().split("-")[0].lower() or None


def whisper_model() -> str:
    """Whisper model size: tiny, base, small, medium, large-v3 (default base)."""
    return os.getenv("ALEXA_WHISPER_MODEL", "").strip() or "base"
