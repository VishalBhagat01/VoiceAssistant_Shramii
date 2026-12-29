from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import psycopg
from psycopg.conninfo import make_conninfo
from backend.database import connections as st, visits
from backend.services.conversation import initialize, turn


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    name = "test_" + uuid4().hex
    with psycopg.connect(st.URL, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
        monkeypatch.setattr(st, "URL", make_conninfo(st.URL, options=f"-c search_path={name}"))
        monkeypatch.setattr(st, "mongo", st.client[name])
        monkeypatch.setenv("USE_MODEL", "false")
        monkeypatch.setenv("LANGSMITH_TRACING", "false")
        try:
            initialize()
            yield
        finally:
            db.execute(f"DROP SCHEMA {name} CASCADE")
            st.client.drop_database(name)


def visit(cid=101):
    with st.connect() as db:
        return visits.lookup(db,cid)


def talk(*lines, cid=101):
    r = turn(cid)
    for line in lines:
        r = turn(cid,line,r["conversation_id"])
    assert st.mongo.turns.find_one({"trace_id":r["trace_id"]})["decision"] == r["result"]
    assert st.mongo.tool_calls.find_one({"trace_id":r["trace_id"]})
    with st.connect() as db:
        assert db.execute("SELECT response FROM call_responses WHERE trace_id=%s",
                          (r["trace_id"],)).fetchone()["response"] == lines[-1]
    return r


def test_wrong_key_then_confirm():
    r = talk("7")
    assert r["reason"] == "Wrong key" and visit()["status"] == "pending"
    r = talk("1","पानी नहीं निकलता, मंदिर के पास, सुबह","हाँ")
    assert r["result"] == "confirmed" and visit()["landmark"] == "मंदिर के पास"


def test_no_answer():
    assert talk("no answer")["result"] == "no_answer"
    assert visit()["status"] == "pending"
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app) as client, client.websocket_connect("/voice") as socket:
        start = client.post("/turn", json={"cid":102}).json()
        socket.send_json({"cid":102,"conversation_id":start["conversation_id"],"text":"no answer"})
        assert socket.receive_json()["result"] == "no_answer"
        assert visit(102)["status"] == "pending"


def test_absent_then_cancel_fifo():
    r = talk("1","Actually, I will not be home")
    assert r["phase"] == "cancel" and visit()["status"] == "pending"
    original = visit()["slot_id"]
    turn(101,"yes",r["conversation_id"])
    assert visit()["status"] == "cancelled"
    assert visit(111)["slot_id"] == original and visit(112)["status"] == "waiting"


def test_vague():
    assert talk("Come sometime after lunch, maybe?")["result"] == "human"
    assert visit()["status"] == "pending"


def test_full_window_and_concurrent_move():
    # Both callers must see an available slot before either approves it.
    ready = Barrier(2, timeout=20)
    def move(cid):
        review = talk("3","leaks, near park, evening",cid=cid)
        assert review["phase"] == "review"
        ready.wait()
        return turn(cid,"yes",review["conversation_id"])
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(move,[101,104]))
    assert sorted(r["result"] for r in results) == ["active","confirmed"]
    assert visit(111)["status"] == "confirmed"
    r = talk("3","not cooling, near gate, afternoon",cid=102)
    assert r["phase"] == "offer" and visit(102)["period"] == "midday"
    turn(102,"yes",r["conversation_id"])
    assert visit(102)["status"] == "waiting"
    talk("2",cid=103)
    assert visit(102)["period"] == "afternoon"
    with st.connect() as db:
        with pytest.raises(psycopg.errors.UniqueViolation):
            with db.transaction():
                db.execute("UPDATE visits SET slot_id=%s WHERE customer_id=105", (visit(102)["slot_id"],))


def test_burning_smell():
    r = talk("1","There is a burning smell from the appliance")
    assert r["result"] == "human" and "Urgent" in r["reason"]
    assert visit()["status"] == "pending"


def test_unquoted_total_and_rag():
    assert "$49" in talk("What is the visit fee?")["reply"]
    assert "90 days" in talk("Is there a warranty?")["reply"]
    r = talk("How much will the repair cost?")
    assert r["result"] == "human" and "don’t know" in r["reply"]
    assert visit()["status"] == "pending"


def test_opt_out():
    assert talk("Do not call me again")["result"] == "opt_out"
    assert visit()["opted_out"] and turn(101)["result"] == "blocked"
