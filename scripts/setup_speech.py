"""One-time model download. The running application only reads local weights."""
import os

from backend.services.speech import CACHE, model

if __name__ == "__main__":
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from faster_whisper.utils import download_model

    download_model("tiny", cache_dir=str(CACHE))
    model()
    print("Local Whisper is ready.")
