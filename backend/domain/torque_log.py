"""Queue live measurements and persist calibrated novelty decisions."""
from pydantic import Field

from core.errors import DomainError
from core.jobs import enqueue
from domain.bench_policy import Code, Phase
from domain.bench_registry import bench, fixture
from domain.novelty_model import novelty
from domain.profile_book import active_profile, profile_traces_rows
from domain.signals import TorqueSignal, check_conditions


class ObservedRun(TorqueSignal):
    code: Code
    bench_code: Code
    revision: int = Field(ge=1)
    lubricant_batch: Code


def run_record(conn, code, *, lock=False):
    clause = " FOR UPDATE" if lock else ""
    result = conn.execute("SELECT * FROM torque_runs WHERE code=%s" + clause, (code,)).fetchone()
    if result is None:
        raise DomainError(404, "Torque run not found")
    return result


def queue_run(conn, data, actor):
    unit = bench(conn, data.bench_code, lock=True)
    setting = fixture(conn, data.bench_code, data.revision)
    if unit["latest_revision"] != data.revision or setting["frozen_at"] is None:
        raise DomainError(409, "Use the current fixture revision with its own frozen reference profile")
    profile = active_profile(conn, data.bench_code, data.revision)
    if profile is None:
        raise DomainError(409, "Fixture revision has no active reference profile")
    check_conditions(setting, data)
    job = enqueue(conn, "grade_torque_profile", {"code": data.code})
    row = conn.execute(
        """
        INSERT INTO torque_runs(code,bench_code,revision,lubricant_batch,profile_id,rpm,tension_n,start_nm,
            steady_nm,ripple_nm,job_id,recorded_by)
        VALUES (%(code)s,%(bench_code)s,%(revision)s,%(lubricant_batch)s,%(profile_id)s,%(rpm)s,%(tension_n)s,
            %(start_nm)s,%(steady_nm)s,%(ripple_nm)s,%(job_id)s,%(actor)s) RETURNING *
        """,
        {**data.model_dump(), "profile_id": profile["id"], "job_id": job["id"], "actor": actor},
    ).fetchone()
    return {"run": row, "job": job}


def classify_run(conn, code):
    row = run_record(conn, code, lock=True)
    if row["phase"] != Phase.QUEUED:
        raise DomainError(409, "Run has already been scored")
    profile = conn.execute(
        "SELECT * FROM reference_profiles WHERE id=%s", (row["profile_id"],),
    ).fetchone()
    if profile is None:
        raise DomainError(409, "Run is not tied to a reference profile")
    reference = profile_traces_rows(conn, profile["id"])
    margin, digest = novelty(reference, row)
    destination = Phase.TEAR_DOWN if margin < 0 else Phase.ROUTINE
    result = conn.execute(
        """
        INSERT INTO torque_findings(run_code,novelty_margin,active_traces,profile_digest,profile_id,profile_no)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING run_code,novelty_margin,active_traces,profile_digest,
            profile_id,profile_no
        """,
        (code, margin, len(reference), digest, profile["id"], profile["profile_no"]),
    ).fetchone()
    conn.execute("UPDATE torque_runs SET phase=%s WHERE code=%s", (destination.value, code))
    return {**result, "phase": destination.value}
