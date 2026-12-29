from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.services import speech, tts

router = APIRouter()


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=600)


@router.post("/speak")
def speak(data: SpeechRequest):
    if not any(c.isalnum() for c in data.text):
        raise HTTPException(400, "No spoken text.")
    try:
        audio = tts.render(data.text)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Local voice unavailable. Run python -m scripts.setup_tts.") from exc
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/transcribe")
async def transcribe(request: Request, language: Literal["en", "hi"] = "en"):
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > speech.MAX_BYTES:
            raise HTTPException(413, "Speak for less than 30 seconds per turn.")
        audio.extend(chunk)
    if not audio or len(audio) % 4:
        raise HTTPException(400, "Expected mono 16 kHz float32 audio.")
    try:
        text = await run_in_threadpool(speech.transcribe, audio, language)
    except ValueError as exc:
        raise HTTPException(400, "Invalid audio.") from exc
    except (ImportError, OSError, RuntimeError) as exc:
        raise HTTPException(503, "Local Whisper unavailable. Run python -m scripts.setup_speech.") from exc
    return {"text": text}
