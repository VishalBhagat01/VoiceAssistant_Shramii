"""Export LangSmith RunTree records, optionally trace the same runs to LangSmith."""
import json
from uuid import uuid4
from unittest.mock import patch

from langchain_core.tracers.base import BaseTracer
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import tracing_context

from backend.agents.graph import graph
from backend.config.settings import ROOT, tracing_enabled
from backend.database import connections, visits
from backend.database.seed import seed
from backend.models.state import Context


class Export(BaseTracer):
    def _persist_run(self, run):
        def serialize(r):
            return {**{key: getattr(r, key) for key in
                       ("id","trace_id","name","run_type","start_time","end_time","inputs","outputs")},
                    "error": r.error.split("Traceback")[0] if r.error else None,
                    "child_runs": [serialize(c) for c in r.child_runs]}
        directory = ROOT / "docs" / "traces"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{run.name}.json").write_text(json.dumps(serialize(run),default=str,
            ensure_ascii=False,indent=2),encoding="utf8")


def showcase():
    with connections.connect() as db:
        try:
            name = "trace_" + uuid4().hex
            db.execute(f"CREATE SCHEMA {name}")
            db.execute(f"SET LOCAL search_path={name}")
            seed(db)
            v = visits.lookup(db, 101)
            state = dict(cid=101, phase="review", original=v["slot_id"], text="yes",
                         attempts=0, result="active", details=dict(problem="leaks",landmark="near park",period="morning"))
            for outcome in ("success", "failed"):
                config = {"run_name":outcome, "callbacks":[Export()]}
                if outcome == "success":
                    assert graph.invoke(state,config,context=Context(db,v))["result"]=="confirmed"
                else:
                    # Reproducible failure in a disposable transaction, never touch real bookings.
                    with patch.object(visits,"assign",side_effect=TimeoutError("Simulated booking timeout")):
                        try:
                            graph.invoke(state,config,context=Context(db,v))
                        except TimeoutError:
                            pass
                        else:
                            raise AssertionError("Expected booking failure")
        finally:
            db.rollback()


if __name__=="__main__":
    with tracing_context(enabled=tracing_enabled()):
        showcase()
    wait_for_all_tracers()
