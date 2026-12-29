from backend.config.settings import WINDOWS
from backend.database import connections, visits
from backend.database.seed import PEOPLE


def get_schedule():
    with connections.connect() as db:
        rows, queue = visits.schedule(db)
    customers = [dict(id=p[0], name=p[1]) for p in PEOPLE if p[0] <= 110]
    return dict(rows=rows, queue=queue, customers=customers, windows=WINDOWS)
