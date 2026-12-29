from typing import TypedDict


class State(TypedDict):
    cid: int
    text: str
    phase: str
    prompt: str
    details: dict
    route: str
    reason: str
    attempts: int
    original: int
    result: str
    history: list[dict]


class Context:
    def __init__(self, db, visit):
        self.db, self.v, self.calls = db, visit, []
        self.ai = "rules"

    def log(self, tool, **data):
        self.calls.append(dict(tool=tool, **data))
