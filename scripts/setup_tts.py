"""Download and verify the two local speech assets once."""
from hashlib import sha256

import httpx

from backend.services.tts import CACHE, WEIGHTS, VOICES, model

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    WEIGHTS: "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    for path, checksum in FILES.items():
        if path.exists() and sha256(path.read_bytes()).hexdigest() == checksum:
            continue
        print("Downloading", path.name)
        response = httpx.get(BASE + path.name, follow_redirects=True, timeout=120)
        response.raise_for_status()
        if sha256(response.content).hexdigest() != checksum:
            raise ValueError(f"Unexpected file checksum for {path.name}")
        path.write_bytes(response.content)
    model()
    print("Kokoro is ready.")
