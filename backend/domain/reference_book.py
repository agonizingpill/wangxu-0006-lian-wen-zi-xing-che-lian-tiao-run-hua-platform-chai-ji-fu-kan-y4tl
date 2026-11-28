"""Assemble the immutable reference trace set for an exact fixture revision."""
from core.errors import DomainError
from domain.bench_policy import Code, MIN_REFERENCE_BATCHES, MIN_TRACES
from domain.bench_registry import bench, fixture
from domain.signals import TorqueSignal, check_conditions


class ReferenceTrace(TorqueSignal):
    trace_code: Code


def reference_rows(conn, code, revision):
    return conn.execute(
        """
        SELECT trace_code,batch_code,rpm,tension_n,start_nm,steady_nm,ripple_nm
        FROM reference_traces WHERE bench_code=%s AND revision=%s ORDER BY trace_code
        """,
        (code, revision),
    ).fetchall()


def add_reference_batch(conn, code, revision, batch_code, traces, actor):
    setting = fixture(conn, code, revision, lock=True)
    if setting["frozen_at"] is not None:
        raise DomainError(409, "Reference traces are locked for a frozen fixture")
    for trace in traces:
        check_conditions(setting, trace)
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO reference_traces(bench_code,revision,trace_code,batch_code,rpm,tension_n,
                start_nm,steady_nm,ripple_nm,recorded_by)
            VALUES (%(bench_code)s,%(revision)s,%(trace_code)s,%(batch_code)s,%(rpm)s,%(tension_n)s,
                %(start_nm)s,%(steady_nm)s,%(ripple_nm)s,%(actor)s)
            """,
            [
                {**trace.model_dump(), "bench_code": code, "revision": revision, "batch_code": batch_code, "actor": actor}
                for trace in traces
            ],
        )
    return {"bench_code": code, "revision": revision, "batch_code": batch_code, "recorded": len(traces)}


def freeze(conn, code, revision, actor):
    unit = bench(conn, code, lock=True)
    setting = fixture(conn, code, revision, lock=True)
    if unit["latest_revision"] != revision:
        raise DomainError(409, "Freeze reference traces on the current fixture")
    if setting["frozen_at"] is not None:
        return setting
    rows = reference_rows(conn, code, revision)
    if len(rows) < MIN_TRACES or len({row["batch_code"] for row in rows}) < MIN_REFERENCE_BATCHES:
        raise DomainError(409, "Fixture requires at least 24 reference traces from at least two clean batches")
    if len({row["tension_n"] for row in rows}) < 4:
        raise DomainError(409, "Reference trace tension does not have sufficient measurement coverage")
    return conn.execute(
        """
        UPDATE bench_fixtures SET frozen_at=now(),frozen_by=%s
        WHERE bench_code=%s AND revision=%s RETURNING *
        """,
        (actor, code, revision),
    ).fetchone()
