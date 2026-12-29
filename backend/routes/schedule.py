from fastapi import APIRouter

from backend.services.schedule import get_schedule

router = APIRouter()


@router.get("/schedule")
def schedule():
    return get_schedule()
