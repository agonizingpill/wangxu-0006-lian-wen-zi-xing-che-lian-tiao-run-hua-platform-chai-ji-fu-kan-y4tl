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
            SELECT r.code,r.bench_code,r.revision,r.lubricant_batch,r.phase,r.job_id,r.recorded_at,
                   r.profile_id,p.profile_no,f.profile_no AS graded_profile_no
            FROM torque_runs r
            LEFT JOIN reference_profiles p ON p.id=r.profile_id
            LEFT JOIN torque_findings f ON f.run_code=r.code
            WHERE (%s::text IS NULL OR r.phase=%s)
            ORDER BY r.recorded_at DESC,r.code LIMIT %s
            """,
            (phase, phase, limit),
        ).fetchall()}


@router.get("/{code}")
def run_detail(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        observed = run_record(conn, code)
        profile = conn.execute(
            "SELECT profile_no, status, activated_at FROM reference_profiles WHERE id=%s",
            (observed["profile_id"],),
        ).fetchone()
        finding = conn.execute("SELECT * FROM torque_findings WHERE run_code=%s", (code,)).fetchone()
        return {"measurement": observed, "profile": profile, "novelty": finding}
