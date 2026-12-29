from backend.config.settings import SQL_DIR


def schedule(db):
    rows = db.execute((SQL_DIR / "schedule.sql").read_text()).fetchall()
    queue = db.execute("""SELECT c.name,w.period FROM waitlist w JOIN visits v ON v.id=w.visit_id
        JOIN customers c ON c.id=v.customer_id WHERE v.day=current_date+1 ORDER BY ticket""").fetchall()
    return rows, queue


def lock_schedule(db):
    db.execute("SELECT pg_advisory_xact_lock(482991)")


def opt_out(db, cid):
    db.execute("UPDATE customers SET opted_out=true WHERE id=%s", (cid,))


def save_details(db, visit_id, details):
    db.execute("UPDATE visits SET problem=%s,landmark=%s WHERE id=%s",
               (details["problem"], details["landmark"], visit_id))


def cancel(db, visit):
    db.execute("UPDATE visits SET slot_id=NULL,status='cancelled' WHERE id=%s", (visit["id"],))
    return promote(db, visit["slot_id"])


def lookup(db, cid):
    return db.execute("""SELECT v.*, c.name,c.address,c.opted_out,s.period FROM visits v
        JOIN customers c ON c.id=v.customer_id LEFT JOIN slots s ON s.id=v.slot_id
        WHERE v.customer_id=%s AND v.day=current_date+1""", (cid,)).fetchone()


def free(db):
    rows = db.execute("""SELECT s.period,s.id FROM slots s LEFT JOIN visits v ON v.slot_id=s.id
        WHERE s.day=current_date+1 AND v.id IS NULL ORDER BY s.id""")
    return {r["period"]: r["id"] for r in rows}


def promote(db, slot):
    if not slot:
        return None
    first = db.execute("""SELECT w.visit_id FROM waitlist w JOIN visits v ON v.id=w.visit_id
        JOIN slots s ON s.day=v.day WHERE s.id=%s AND (w.period IS NULL OR w.period=s.period)
        ORDER BY ticket LIMIT 1 FOR UPDATE OF w""", (slot,)).fetchone()
    if first:
        vid = first["visit_id"]
        db.execute("DELETE FROM waitlist WHERE visit_id=%s", (vid,))
        db.execute("UPDATE visits SET status='confirmed',slot_id=%s WHERE id=%s", (slot, vid))
        return vid


def assign(db, visit, slot, preference=None):
    # The caller holds the schedule lock through both writes and FIFO promotion.
    old = visit["slot_id"]
    if slot is None:
        db.execute("INSERT INTO waitlist(visit_id,period) VALUES(%s,%s)", (visit["id"], preference))
    db.execute("UPDATE visits SET slot_id=%s,status=%s WHERE id=%s",
               (slot, "confirmed" if slot else "waiting", visit["id"]))
    return promote(db, old) if old != slot else None
