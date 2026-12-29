from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    cid: int
    text: str = Field(default="", max_length=500)
    conversation_id: str | None = None


class Details(BaseModel):
    problem: str | None = None
    landmark: str | None = None
    period: Literal["morning", "midday", "afternoon", "evening"] | None = None


class Interpretation(Details):
    intent: Literal["greeting", "confirm", "reschedule", "cancel", "details",
                    "repeat", "booking", "question", "human", "urgent", "unclear"]
