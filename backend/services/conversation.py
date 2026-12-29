from uuid import uuid4

from langsmith import tracing_context

from backend.agents.graph import graph
from backend.config.settings import tracing_enabled
from backend.database import connections, conversations, visits
from backend.database.seed import seed
from backend.models.state import Context
from backend.services.dialogue import compose


def initialize():
    with connections.connect() as db:
        seed(db)
    conversations.create_indexes()


def turn(cid, text="", conversation_id=None):
    sid = conversation_id or str(uuid4())
    trace = uuid4()
    with connections.connect() as db:
        # Serialize each customer's turns. The shared lock is only taken for slot writes.
        db.execute("SELECT pg_advisory_xact_lock(482992, %s)", (cid,))
        v = visits.lookup(db, cid)
        if not v:
            raise ValueError("No visit for tomorrow")
        if conversation_id:
            doc = conversations.find(sid, cid)
            if not doc or doc["state"]["result"] != "active" or doc["visit_id"] != v["id"]:
                raise ValueError("Start a new conversation")
            state = doc["state"]
            if not text.strip():
                raise ValueError("Empty reply")
        else:
            if text:
                raise ValueError("Start a conversation before replying")
            state = dict(cid=cid, phase="start", details={}, attempts=0, result="active", history=[])
        ctx = Context(db, v)
        with tracing_context(enabled=tracing_enabled()):
            state = graph.invoke({**state, "text": text}, context=ctx,
                                 config={"run_id": trace, "run_name": "Shramii",
                                         "metadata": {"conversation_id": sid}})
            compose(ctx, state)
        state["history"] = (state.get("history", []) + [{"customer": text, "agent": state["prompt"]}])[-3:]
        conversations.record(db, v["id"], sid, trace, text, state, ctx.calls)
    return dict(conversation_id=sid, trace_id=str(trace), reply=state["prompt"],
                result=state["result"], phase=state["phase"], reason=state["reason"],
                details=state["details"], ai=ctx.ai)
