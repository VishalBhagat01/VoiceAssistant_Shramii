import wave
from io import BytesIO

import numpy as np
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import tts


def test_speech_pronunciation():
    assert tts.spoken("Shramii • $49 • 9 to 11 AM") == "Shramee 49 dollars 9 to 11 A M"


def test_wav_route(monkeypatch):
    class Voice:
        def create(self, text, voice, **options):
            assert voice == "af_heart"
            return np.sin(np.arange(2400) / 10), 24000

    monkeypatch.setattr(tts, "model", Voice)
    tts.render.cache_clear()
    try:
        client = TestClient(app)
        assert client.post("/speak", json={"text": " "}).status_code == 400
        response = client.post("/speak", json={"text": "Hello Maya"})
        assert response.headers["content-type"] == "audio/wav"
        with wave.open(BytesIO(response.content)) as wav:
            assert wav.getframerate() == 24000 and wav.getnframes() == 2400
    finally:
        tts.render.cache_clear()
