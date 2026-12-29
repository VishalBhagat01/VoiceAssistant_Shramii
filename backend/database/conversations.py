from datetime import datetime, timezone
from uuid import UUID

from backend.database import connections


def create_indexes():
    connections.mongo.turns.create_index("trace_id", unique=True)
    connections.mongo.tool_calls.create_index("conversation_id")


def find(sid, cid):
    return connections.mongo.conversations.find_one({"_id": sid, "state.cid": cid})


def record(db, visit_id, sid, trace, text, state, calls):
    mongo = connections.mongo
    common = dict(conversation_id=sid, trace_id=str(trace), at=datetime.now(timezone.utc))
    db.execute("""INSERT INTO call_responses(visit_id,conversation_id,trace_id,response,decision,reason)
               VALUES(%s,%s,%s,%s,%s,%s)""",
               (visit_id, UUID(sid), trace, text or "[start]", state["result"], state["reason"]))
    mongo.turns.insert_one(dict(**common, user=text, agent=state["prompt"],
                                decision=state["result"], reason=state["reason"], extracted=state["details"]))
    mongo.tool_calls.insert_many([{**common, **call} for call in calls])
    mongo.conversations.replace_one({"_id": sid}, dict(**common, state=state, visit_id=visit_id), upsert=True)
