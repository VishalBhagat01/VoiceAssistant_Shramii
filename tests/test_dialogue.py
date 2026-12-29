"""Exercise local inference boundaries without requiring a running model."""
import json

import httpx
import pytest

from backend.models.state import Context
from backend.services import dialogue


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv("USE_MODEL", "true")
    ctx = Context(None, {"name": "Maya Patel", "appliance": "washer"})

    def answer(content):
        def post(url, **kwargs):
            assert url == "http://127.0.0.1:11434/api/chat"
            assert kwargs["trust_env"] is False
            expected = "qwen2.5:3b" if "format" in kwargs["json"] else "qwen2.5:0.5b"
            assert kwargs["json"]["model"] == expected
            if content is None:
                raise httpx.ConnectError("Ollama stopped")
            return httpx.Response(200, request=httpx.Request("POST", url),
                                  json={"message": {"content": content}})
        monkeypatch.setattr(dialogue.httpx, "post", post)
    return ctx, answer


@pytest.mark.parametrize("line,expected", [
    ("Hi Maya, will tomorrow still work for the washer visit?", "generated"),
    ("Your washer visit is today. Does tomorrow work?", "guarded"),
    ("Tomorrow is confirmed. Is that fine?", "guarded"),
    (None, "offline"),
])
def test_greeting(local, line, expected):
    ctx, answer = local
    answer(line)
    state = dict(phase="menu", prompt="Original menu", reason="", text="", details={})
    dialogue.compose(ctx, state)
    assert ctx.ai == expected
    if expected == "generated":
        assert state["prompt"].startswith(line)
    else:
        assert state["prompt"] == "Original menu"


def test_only_customer_supplied_landmarks(local):
    ctx, answer = local
    answer(json.dumps(dict(intent="details", problem="loud rattle", landmark="park", period=None)))
    result = dialogue.understand(ctx, "problem", "It makes a loud rattle")
    assert result.problem == "loud rattle" and result.landmark is None


def test_simple_symptom_skips_classification(local, monkeypatch):
    from types import SimpleNamespace
    from backend.agents import nodes
    ctx, answer = local
    ctx.v["slot_id"] = 1
    monkeypatch.setattr(nodes, "understand", lambda *_: pytest.fail("Extra model call"))
    state = dict(original=1, phase="problem", result="active", details={},
                 text="My washing machine makes a loud noise when it spins.")
    state.update(nodes.collect(state, SimpleNamespace(context=ctx)))
    assert state["phase"] == "landmark"
    answer("What landmark is close to your home?")
    dialogue.compose(ctx, state)
    assert ctx.ai == "generated"
    assert len(ctx.calls) == 1


def test_silent_and_malformed_microphone_input():
    from backend.services.speech import transcribe
    assert transcribe(bytes(6400), "en") == ""
    with pytest.raises(ValueError):
        transcribe(b"\xff" * 6400, "en")
