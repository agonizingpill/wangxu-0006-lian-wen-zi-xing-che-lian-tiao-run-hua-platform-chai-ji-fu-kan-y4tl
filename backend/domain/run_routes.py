"""Record and retrieve no-load test runs through the calibration gate."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.bench_policy import Phase
from domain.torque_log import ObservedRun, queue_run, run_record

router = APIRouter(prefix="/runs", tags=["空转力矩"])


@router.post("", status_code=202)
def measure(data: ObservedRun, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return queue_run(conn, data, actor["username"])


@router.get("")
def recent_runs(phase: Phase | None = None, limit: int = Query(30, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        return {"runs": conn.execute(
            """
            SELECT code,bench_code,revision,lubricant_batch,phase,job_id,recorded_at
            FROM torque_runs WHERE (%s::text IS NULL OR phase=%s)
            ORDER BY recorded_at DESC,code LIMIT %s
            """,
            (phase, phase, limit),
        ).fetchall()}


@router.get("/{code}")
def run_detail(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        observed = run_record(conn, code)
        finding = conn.execute("SELECT * FROM torque_findings WHERE run_code=%s", (code,)).fetchone()
        return {"measurement": observed, "novelty": finding}
