"""Local-only transcription of mono 16 kHz float32 microphone samples."""
from functools import lru_cache
import logging
from threading import Lock

import numpy as np

from backend.config.settings import ROOT

CACHE = ROOT / ".cache" / "speech"
MAX_BYTES = 30 * 16000 * 4
_lock = Lock()


@lru_cache(maxsize=1)
def model():
    from faster_whisper import WhisperModel
    return WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=3,
                        download_root=str(CACHE), local_files_only=True)


def preload():
    if CACHE.is_dir():
        try:
            with _lock:
                model()
        except (ImportError, OSError, RuntimeError, ValueError):
            logging.getLogger(__name__).warning("Whisper not ready. Run python -m scripts.setup_speech")


def transcribe(audio, language):
    samples = np.frombuffer(audio, dtype="<f4")
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) > 2:
        raise ValueError("Invalid audio")
    if np.max(np.abs(samples)) < 0.005:
        return ""
    with _lock:
        segments, _ = model().transcribe(samples, language=language, beam_size=1,
                                         temperature=0, condition_on_previous_text=False,
                                         without_timestamps=True, vad_filter=False)
        return " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()
