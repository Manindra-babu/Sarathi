from typing import Any

import duckdb

from db.models import PendingAction, Run, Watch
from db.session import SessionLocal


def get_dashboard_stats(user_id: str) -> dict[str, Any]:
    """Compute run & approval analytics using DuckDB over the user's records."""
    db = SessionLocal()
    try:
        runs = db.query(Run).filter(Run.user_id == user_id).all()
        actions = db.query(PendingAction).filter(PendingAction.user_id == user_id).all()
        watches = db.query(Watch).filter(Watch.user_id == user_id).all()
    finally:
        db.close()

    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE r (status VARCHAR, tokens_in INT, tokens_out INT)")
    for run in runs:
        con.execute("INSERT INTO r VALUES (?, ?, ?)", [run.status, run.tokens_in or 0, run.tokens_out or 0])

    row = con.execute("SELECT COUNT(*), COALESCE(SUM(tokens_in + tokens_out), 0) FROM r").fetchone()
    total_runs = int(row[0]) if row else 0
    total_tokens = int(row[1]) if row else 0

    pending_count = sum(1 for a in actions if a.status == "pending")
    approved_count = sum(1 for a in actions if a.status in ("approved", "executed"))
    con.close()

    return {
        "total_runs": total_runs,
        "total_tokens": total_tokens,
        "pending_approvals": pending_count,
        "approved_actions": approved_count,
        "active_watches": sum(1 for w in watches if w.enabled == 1),
    }
