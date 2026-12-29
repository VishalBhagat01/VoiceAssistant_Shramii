from backend.config.settings import SQL_DIR, WINDOWS

PEOPLE = [
    (101, "Maya Patel", "14 Lake Road", "washer", "won't drain", "morning"),
    (102, "Sam Roy", "20 Park Lane", "fridge", "isn't cooling", "midday"),
    (103, "Jo Lee", "6 Hill Street", "oven", "won't heat", "afternoon"),
]
for i, name in enumerate(["Ana Das","Ali Khan","Priya Shah","Dev Rao","Zoe Lin","Kai Sen","Uma Jain",
                          "Eva Tan","Jay Singh","Arun Dev","Nia Bose"], 3):
    PEOPLE.append((101+i, name, f"{30+i} Rose Lane", "washer", "leaks",
                   list(WINDOWS)[i % 3] if i < 9 else "evening" if i == 9 else None))


def seed(db):
    db.execute((SQL_DIR / "schema.sql").read_text())
    for tech, label in enumerate(["Neha", "Ben", "Ravi"], 1):
        db.execute("INSERT INTO technicians VALUES(%s,%s) ON CONFLICT DO NOTHING", (tech, label))
        for period in WINDOWS:
            if tech == 3 and period == "evening":
                continue
            db.execute("""INSERT INTO slots(day,period,technician_id)
                VALUES(current_date+1,%s,%s) ON CONFLICT DO NOTHING""", (period, tech))
    for cid, name, address, appliance, problem, period in PEOPLE:
        db.execute("INSERT INTO customers(id,name,address) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                   (cid, name, address))
        tech = (cid-101)//3+1 if cid < 110 else 1
        row = db.execute("""INSERT INTO visits(customer_id,day,appliance,problem,slot_id,status)
            VALUES(%s,current_date+1,%s,%s,(SELECT id FROM slots WHERE day=current_date+1
            AND period=%s AND technician_id=%s),%s) ON CONFLICT DO NOTHING RETURNING id""",
            (cid, appliance, problem, period, tech, "pending" if period else "waiting")).fetchone()
        if row and not period:
            db.execute("INSERT INTO waitlist(visit_id,period) VALUES(%s,'morning')", (row["id"],))
