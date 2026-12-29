from contextlib import asynccontextmanager
from threading import Thread

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from backend.config.settings import FRONTEND
from backend.routes import conversation, schedule, speech
from backend.services.conversation import initialize
from backend.services.speech import preload
from backend.services import tts


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(initialize)
    Thread(target=preload, daemon=True).start()
    Thread(target=tts.preload, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(conversation.router)
app.include_router(schedule.router)
app.include_router(speech.router)
app.mount("/static", StaticFiles(directory=FRONTEND / "static"))


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")
