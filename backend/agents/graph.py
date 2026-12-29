from langgraph.graph import END, START, StateGraph

from backend.agents.nodes import collect, confirm, escalate, identify, reschedule, waitlist
from backend.models.state import Context, State

builder = StateGraph(State, context_schema=Context)
for node in (identify, collect, reschedule, waitlist, escalate, confirm):
    builder.add_node(node)
builder.add_edge(START, "identify")
builder.add_edge("identify", "collect")
builder.add_conditional_edges("collect", lambda s: s["route"],
                              {name: name for name in ("reschedule","waitlist","escalate","confirm")} | {"end": END})
for name in ("reschedule","waitlist","escalate","confirm"):
    builder.add_edge(name, END)
graph = builder.compile()
