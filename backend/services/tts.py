"""Local Kokoro inference. No web credentials or remote synthesis."""
from functools import lru_cache
from io import BytesIO
import logging
import re
from threading import Lock
import wave

import numpy as np

from backend.config.settings import ROOT

CACHE = ROOT / ".cache" / "tts"
WEIGHTS = CACHE / "kokoro-v1.0.int8.onnx"
VOICES = CACHE / "voices-v1.0.bin"
AGENT = "af_heart"
_lock = Lock()


@lru_cache(maxsize=1)
def model():
    if not WEIGHTS.is_file() or not VOICES.is_file():
        raise FileNotFoundError("Run python -m scripts.setup_tts")
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    session = ort.InferenceSession(str(WEIGHTS), options, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(VOICES))


def preload():
    if WEIGHTS.exists() and VOICES.exists():
        try:
            with _lock:
                model()
        except Exception:
            logging.getLogger(__name__).exception("Unable to load local voice")


def spoken(text):
    text = text.replace("•", " ").replace("—", ", ").replace("’", "'")
    text = re.sub(r"\bShramii\b", "Shramee", text)
    text = re.sub(r"\$(\d+)\b", r"\1 dollars", text)
    text = re.sub(r"\b(\d+) (AM|PM)\b", lambda m: m[1] + " " + " ".join(m[2]), text)
    return " ".join(text.split())


@lru_cache(maxsize=24)
def render(text, voice=AGENT):
    with _lock:
        samples, rate = model().create(spoken(text), voice=voice,
                                       speed=1.03 if voice == AGENT else 1.0,
                                       sentence_pause=0.19, clause_pause=0.08)
    if not len(samples):
        raise ValueError("No speech")
    samples = samples * min(2.5, 0.92 / max(float(np.abs(samples).max()), 0.001))
    output = BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        wav.writeframes((samples * 32767).astype("<i2").tobytes())
    return output.getvalue()
