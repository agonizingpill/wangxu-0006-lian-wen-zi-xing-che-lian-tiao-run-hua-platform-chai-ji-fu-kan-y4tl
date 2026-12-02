"""Version reference profiles, compare candidates against the active profile on
shared holdout batches, and switch profiles only when false positives do not rise."""
from collections import defaultdict

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, model_validator

from core.errors import DomainError
from domain.bench_policy import Code, MIN_REFERENCE_BATCHES, MIN_TRACES
from domain.bench_registry import bench, fixture
from domain.novelty_model import fit, margins, profile_digest
from domain.signals import TorqueSignal, check_conditions

PROFILE_TRACE_FIELDS = "trace_code,batch_code,rpm,tension_n,start_nm,steady_nm,ripple_nm"


class TraceReading(TorqueSignal):
    trace_code: Code


class BatchSubmission(BaseModel):
    batch_code: Code
    traces: list[TraceReading] = Field(min_length=1, max_length=150)


class ProfileSubmission(BaseModel):
    batches: list[BatchSubmission] = Field(min_length=MIN_REFERENCE_BATCHES, max_length=10)


def _flatten(batches):
    return [
        {**trace.model_dump(), "batch_code": batch.batch_code}
        for batch in batches for trace in batch.traces
    ]


def profile_traces_rows(conn, profile_id):
    return conn.execute(
        f"SELECT {PROFILE_TRACE_FIELDS} FROM profile_traces WHERE profile_id=%s ORDER BY trace_code",
        (profile_id,),
    ).fetchall()


def holdout_rows(conn, code, revision):
    return conn.execute(
        f"SELECT {PROFILE_TRACE_FIELDS} FROM holdout_traces "
        "WHERE bench_code=%s AND revision=%s ORDER BY batch_code,trace_code",
        (code, revision),
    ).fetchall()


def active_profile(conn, code, revision, *, lock=False):
    clause = " FOR UPDATE" if lock else ""
    return conn.execute(
        "SELECT * FROM reference_profiles WHERE bench_code=%s AND revision=%s "
        "AND status='active' ORDER BY profile_no DESC LIMIT 1" + clause,
        (code, revision),
    ).fetchone()


def profile_by_no(conn, code, revision, profile_no, *, lock=False):
    clause = " FOR UPDATE" if lock else ""
    row = conn.execute(
        "SELECT * FROM reference_profiles WHERE bench_code=%s AND revision=%s AND profile_no=%s" + clause,
        (code, revision, profile_no),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Reference profile not found")
    return row


def _current_fixture(conn, code, revision):
    unit = bench(conn, code, lock=True)
    setting = fixture(conn, code, revision, lock=True)
    if unit["latest_revision"] != revision:
        raise DomainError(409, "Manage reference profiles on the current fixture")
    return setting


def _ensure_batch_separate_from_holdout(conn, code, revision, traces):
    for trace in traces:
        used = conn.execute(
            "SELECT 1 FROM holdout_traces WHERE bench_code=%s AND revision=%s "
            "AND (batch_code=%s OR trace_code=%s) LIMIT 1",
            (code, revision, trace["batch_code"], trace["trace_code"]),
        ).fetchone()
        if used is not None:
            raise DomainError(409, "Holdout batches must not participate in the profile fit")


def _ensure_batch_separate_from_profiles(conn, code, revision, traces):
    for trace in traces:
        used = conn.execute(
            """
            SELECT 1 FROM profile_traces pt
            JOIN reference_profiles p ON p.id=pt.profile_id
            WHERE p.bench_code=%s AND p.revision=%s
              AND (pt.batch_code=%s OR pt.trace_code=%s) LIMIT 1
            """,
            (code, revision, trace["batch_code"], trace["trace_code"]),
        ).fetchone()
        if used is not None:
            raise DomainError(409, "Holdout batches must not participate in the profile fit")


def _ensure_batch_separate_from_reference(conn, code, revision, traces):
    for trace in traces:
        used = conn.execute(
            "SELECT 1 FROM reference_traces WHERE bench_code=%s AND revision=%s "
            "AND (batch_code=%s OR trace_code=%s) LIMIT 1",
            (code, revision, trace["batch_code"], trace["trace_code"]),
        ).fetchone()
        if used is not None:
            raise DomainError(409, "Holdout batches must not participate in the profile fit")


def add_holdout_batch(conn, code, revision, body, actor):
    setting = _current_fixture(conn, code, revision)
    traces = _flatten([body])
    for trace in traces:
        check_conditions(setting, trace)
    _ensure_batch_separate_from_profiles(conn, code, revision, traces)
    _ensure_batch_separate_from_reference(conn, code, revision, traces)
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO holdout_traces(bench_code,revision,batch_code,trace_code,rpm,tension_n,
                start_nm,steady_nm,ripple_nm,recorded_by)
            VALUES (%(bench_code)s,%(revision)s,%(batch_code)s,%(trace_code)s,%(rpm)s,%(tension_n)s,
                %(start_nm)s,%(steady_nm)s,%(ripple_nm)s,%(actor)s)
            """,
            [
                {**trace, "bench_code": code, "revision": revision, "actor": actor}
                for trace in traces
            ],
        )
    return {"bench_code": code, "revision": revision, "batch_code": body.batch_code, "recorded": len(traces)}


class ProfileRequest(BaseModel):
    """Accept one candidate (``batches``) or several submitted together (``profiles``/``candidates``)."""

    batches: list[BatchSubmission] | None = Field(default=None, min_length=MIN_REFERENCE_BATCHES, max_length=10)
    profiles: list[ProfileSubmission] | None = Field(default=None, min_length=1, max_length=5)
    candidates: list[ProfileSubmission] | None = Field(default=None, min_length=1, max_length=5)

    @model_validator(mode="after")
    def one_shape(self):
        shapes = [self.batches is not None, self.profiles is not None, self.candidates is not None]
        if sum(shapes) != 1:
            raise ValueError("Provide batches for one profile, or profiles/candidates for several")
        return self

    def submissions(self):
        if self.profiles is not None:
            return self.profiles
        if self.candidates is not None:
            return self.candidates
        return [ProfileSubmission(batches=self.batches)]


def submit_candidates(conn, code, revision, body, actor):
    """Submit one or more candidate profiles together in a single transaction."""
    created = [create_profile(conn, code, revision, item, actor) for item in body.submissions()]
    return {"profiles": created}


def create_profile(conn, code, revision, body, actor):
    setting = _current_fixture(conn, code, revision)
    if setting["frozen_at"] is None:
        raise DomainError(409, "Freeze the fixture reference profile before submitting a new one")
    traces = _flatten(body.batches)
    codes = [trace["trace_code"] for trace in traces]
    if len(set(codes)) != len(codes):
        raise DomainError(409, "Profile trace codes must be unique")
    if len(traces) < MIN_TRACES:
        raise DomainError(409, "A reference profile requires at least 24 traces")
    batches = {trace["batch_code"] for trace in traces}
    if len(batches) < MIN_REFERENCE_BATCHES:
        raise DomainError(409, "A reference profile requires at least two clean batches")
    if len({trace["tension_n"] for trace in traces}) < 4:
        raise DomainError(409, "Reference trace tension does not have sufficient measurement coverage")
    for trace in traces:
        check_conditions(setting, trace)
    _ensure_batch_separate_from_holdout(conn, code, revision, traces)

    profile_no = conn.execute(
        "SELECT COALESCE(MAX(profile_no),0)+1 AS next FROM reference_profiles "
        "WHERE bench_code=%s AND revision=%s",
        (code, revision,),
    ).fetchone()["next"]
    row = conn.execute(
        """
        INSERT INTO reference_profiles(bench_code,revision,profile_no,status,created_by)
        VALUES (%s,%s,%s,'candidate',%s) RETURNING *
        """,
        (code, revision, profile_no, actor),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO profile_traces(profile_id,trace_code,batch_code,rpm,tension_n,start_nm,
                steady_nm,ripple_nm,recorded_by)
            VALUES (%(profile_id)s,%(trace_code)s,%(batch_code)s,%(rpm)s,%(tension_n)s,%(start_nm)s,
                %(steady_nm)s,%(ripple_nm)s,%(actor)s)
            """,
            [{**trace, "profile_id": row["id"], "actor": actor} for trace in traces],
        )
    return {**row, "trace_count": len(traces), "batches": sorted(batches)}


def validate_profile(conn, code, revision, profile_no, actor):
    _current_fixture(conn, code, revision)
    candidate = profile_by_no(conn, code, revision, profile_no)
    if candidate["status"] != "candidate":
        raise DomainError(409, "Only a candidate reference profile can be validated")
    baseline = active_profile(conn, code, revision)
    if baseline is None:
        raise DomainError(409, "No active reference profile to compare against")
    candidate_rows = profile_traces_rows(conn, candidate["id"])
    baseline_rows = profile_traces_rows(conn, baseline["id"])
    holdout = holdout_rows(conn, code, revision)
    if not holdout:
        raise DomainError(409, "Record holdout known-good batches before validating a profile")

    candidate_model = fit(candidate_rows)
    baseline_model = fit(baseline_rows)
    grouped = defaultdict(list)
    for row in holdout:
        grouped[row["batch_code"]].append(row)

    batches = []
    passed = True
    for batch_code in sorted(grouped):
        observations = grouped[batch_code]
        baseline_margins = margins(baseline_model, observations)
        candidate_margins = margins(candidate_model, observations)
        baseline_flagged = sum(1 for value in baseline_margins if value < 0)
        candidate_flagged = sum(1 for value in candidate_margins if value < 0)
        baseline_rate = baseline_flagged / len(observations)
        candidate_rate = candidate_flagged / len(observations)
        increased = candidate_rate > baseline_rate
        passed = passed and not increased
        batches.append({
            "batch_code": batch_code,
            "traces": len(observations),
            "baseline_flagged": baseline_flagged,
            "candidate_flagged": candidate_flagged,
            "baseline_false_positive_rate": baseline_rate,
            "candidate_false_positive_rate": candidate_rate,
            "false_positive_rate_increased": increased,
        })

    candidate_digest = profile_digest(candidate_rows)
    baseline_digest = profile_digest(baseline_rows)
    holdout_digest = profile_digest(holdout)
    record = conn.execute(
        """
        INSERT INTO profile_validations(profile_id,baseline_profile_id,candidate_digest,baseline_digest,
            holdout_digest,passed,results,validated_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *
        """,
        (candidate["id"], baseline["id"], candidate_digest, baseline_digest, holdout_digest,
         passed, Jsonb(batches), actor),
    ).fetchone()
    return {
        **record,
        "profile_no": candidate["profile_no"],
        "baseline_profile_no": baseline["profile_no"],
        "batches": batches,
    }


def activate_profile(conn, code, revision, profile_no, actor):
    _current_fixture(conn, code, revision)
    candidate = profile_by_no(conn, code, revision, profile_no, lock=True)
    if candidate["status"] == "active":
        return candidate
    if candidate["status"] != "candidate":
        raise DomainError(409, "Only a candidate reference profile can be activated")
    baseline = active_profile(conn, code, revision, lock=True)
    if baseline is None:
        raise DomainError(409, "No active reference profile to replace")
    validation = conn.execute(
        "SELECT * FROM profile_validations WHERE profile_id=%s ORDER BY id DESC LIMIT 1",
        (candidate["id"],),
    ).fetchone()
    if validation is None:
        raise DomainError(409, "Validate the candidate against holdout batches before switching")
    if not validation["passed"]:
        raise DomainError(409, "Candidate raises false positives on holdout batches; the active profile is retained")
    if validation["baseline_profile_id"] != baseline["id"]:
        raise DomainError(409, "The active profile changed; re-validate the candidate against the new profile")
    current_holdout = profile_digest(holdout_rows(conn, code, revision))
    if validation["holdout_digest"] != current_holdout:
        raise DomainError(409, "Holdout batches changed; re-validate the candidate against the same holdout set")

    conn.execute(
        "UPDATE reference_profiles SET status='retired' WHERE id=%s", (baseline["id"],),
    )
    switched = conn.execute(
        """
        UPDATE reference_profiles SET status='active',activated_by=%s,activated_at=now()
        WHERE id=%s RETURNING *
        """,
        (actor, candidate["id"]),
    ).fetchone()
    return switched


def release_profile(conn, code, revision, profile_no):
    row = profile_by_no(conn, code, revision, profile_no)
    traces = profile_traces_rows(conn, row["id"])
    validation = conn.execute(
        "SELECT * FROM profile_validations WHERE profile_id=%s ORDER BY id DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    return {
        **row,
        "trace_count": len(traces),
        "batches": sorted({trace["batch_code"] for trace in traces}),
        "profile_digest": profile_digest(traces),
        "latest_validation": validation,
    }


def profile_index(conn, code, revision):
    rows = conn.execute(
        """
        SELECT p.*, COUNT(pt.trace_code) AS trace_count
        FROM reference_profiles p LEFT JOIN profile_traces pt ON pt.profile_id=p.id
        WHERE p.bench_code=%s AND p.revision=%s
        GROUP BY p.id ORDER BY p.profile_no
        """,
        (code, revision),
    ).fetchall()
    result = []
    for row in rows:
        traces = profile_traces_rows(conn, row["id"])
        latest = conn.execute(
            "SELECT passed,created_at FROM profile_validations WHERE profile_id=%s ORDER BY id DESC LIMIT 1",
            (row["id"],),
        ).fetchone()
        result.append({
            **row,
            "digest": profile_digest(traces),
            "latest_validation": latest,
        })
    return {"bench": code, "revision": revision, "profiles": result}


def register_initial_profile(conn, code, revision, actor, frozen_at, traces):
    """Expose the first frozen reference set as the active profile."""
    row = conn.execute(
        """
        INSERT INTO reference_profiles(bench_code,revision,profile_no,status,created_by,
            activated_by,activated_at)
        VALUES (%s,%s,1,'active',%s,%s,%s) RETURNING *
        """,
        (code, revision, actor, actor, frozen_at),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO profile_traces(profile_id,trace_code,batch_code,rpm,tension_n,start_nm,
                steady_nm,ripple_nm,recorded_by)
            VALUES (%(profile_id)s,%(trace_code)s,%(batch_code)s,%(rpm)s,%(tension_n)s,%(start_nm)s,
                %(steady_nm)s,%(ripple_nm)s,%(recorded_by)s)
            """,
            [
                {**trace, "profile_id": row["id"]} for trace in traces
            ],
        )
    return row
