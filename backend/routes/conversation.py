from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from backend.models.schemas import Message
from backend.services.conversation import turn

router = APIRouter()


@router.post("/turn")
def message(data: Message):
    try:
        return turn(**data.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.websocket("/voice")
async def voice(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            data = await ws.receive_json()
            try:
                result = await run_in_threadpool(turn, **Message.model_validate(data).model_dump())
                await ws.send_json(result)
            except ValueError as exc:
                await ws.send_json({"error": str(exc)})
    except WebSocketDisconnect:
        pass
