import numpy as np
from faster_whisper import WhisperModel

from .voice_locale import stt_language, whisper_model

# Global model instance to avoid reloading
_model = None


def get_model(model_size: str | None = None, device: str = "cpu", compute_type: str = "int8") -> WhisperModel:
    """Retrieve or initialize the global WhisperModel instance (size from ALEXA_WHISPER_MODEL, default base)."""
    global _model
    if _model is None:
        _model = WhisperModel(model_size or whisper_model(), device=device, compute_type=compute_type)
    return _model


def transcribe_audio(audio_data: np.ndarray, sample_rate: int = 16000, language: str | None = None) -> str:
    """Transcribe audio data (float32 numpy array) in Alexa's language.

    ``language`` defaults to the ALEXA_LOCALE language (see voice_locale); telling whisper the language avoids
    short German replies being misheard as English.
    """
    model = get_model()
    lang = language or stt_language()

    # faster-whisper expects float32 array or file path.
    # We have float32 array from sounddevice.

    segments, _info = model.transcribe(audio_data, beam_size=5, language=lang)

    text_segments = []
    for segment in segments:
        text_segments.append(segment.text)

    return " ".join(text_segments).strip()
