"""Local speech-to-text for Telegram voice messages using faster-whisper."""

from . import config


_model = None
_unavailable = False


def _get_model():
    global _model, _unavailable
    if _model is not None or _unavailable:
        return _model

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        _unavailable = True
        return None

    try:
        _model = WhisperModel(config.WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
    except (ImportError, OSError, RuntimeError):
        _unavailable = True
        return None
    return _model


def transcribe(audio_path: str):
    """Return a local transcript, or None when faster-whisper is unavailable."""
    model = _get_model()
    if model is None:
        return None
    segments, _info = model.transcribe(audio_path, beam_size=1)
    return " ".join(segment.text.strip() for segment in segments).strip()
