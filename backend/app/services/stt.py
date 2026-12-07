"""Local multilingual speech-to-text using faster-whisper."""
from pathlib import Path
import os

_model = None

LANG_CODES = {
    "English": "en", "Hindi": "hi", "Telugu": "te", "Tamil": "ta",
    "Kannada": "kn", "Malayalam": "ml",
}

def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        # Base is more reliable than tiny for Indian-language speech while still
        # being practical for a laptop CPU. Override with WHISPER_MODEL if needed.
        model_size = os.getenv("WHISPER_MODEL", "base")
        _model = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _model

def transcribe_audio(audio_path: Path, language_name: str):
    if not audio_path.exists() or audio_path.stat().st_size < 1000:
        raise RuntimeError("The recording is empty or too short. Hold Speak, talk for 2-5 seconds, then press Stop & Process.")
    model = _get_model()
    lang = LANG_CODES.get(language_name)
    segments, info = model.transcribe(
        str(audio_path),
        language=lang,
        task="transcribe",
        beam_size=5,
        vad_filter=False,
        condition_on_previous_text=False,
        temperature=0,
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()
    if not text:
        raise RuntimeError(f"Whisper received the audio but detected no speech for {language_name}. Speak clearly for 2-5 seconds and try again.")
    return {
        "text": text,
        "language": info.language,
        "language_probability": round(float(info.language_probability), 3),
    }
