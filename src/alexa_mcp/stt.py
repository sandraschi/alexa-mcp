import numpy as np
from faster_whisper import WhisperModel

from .voice_locale import stt_language, whisper_model

# Loaded models by size, so switching Alexa between English (base) and Japanese (small) loads each once.
_models: dict[str, WhisperModel] = {}


def get_model(model_size: str | None = None, device: str = "cpu", compute_type: str = "int8") -> WhisperModel:
    """Return the WhisperModel for this size (default from voice_locale.whisper_model), loading it once."""
    size = model_size or whisper_model()
    if size not in _models:
        _models[size] = WhisperModel(size, device=device, compute_type=compute_type)
    return _models[size]


def transcribe_audio(
    audio_data: np.ndarray, sample_rate: int = 16000, language: str | None = None, locale: str | None = None
) -> str:
    """Transcribe audio data (float32 numpy array) in Alexa's language.

    ``locale`` is a per-call Alexa locale (``ja-JP``); without it ALEXA_LOCALE applies. ``language`` (a whisper
    code like ``ja``) overrides both. Telling whisper the language avoids short replies being misheard as English.
    """
    model = get_model(whisper_model(locale))
    lang = language or stt_language(locale)

    # faster-whisper expects float32 array or file path.
    # We have float32 array from sounddevice.

    segments, _info = model.transcribe(audio_data, beam_size=5, language=lang)

    text_segments = []
    for segment in segments:
        text_segments.append(segment.text)

    return " ".join(text_segments).strip()
