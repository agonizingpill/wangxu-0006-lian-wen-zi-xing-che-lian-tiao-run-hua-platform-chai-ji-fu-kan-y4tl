"""Record physical teardown findings and independently seal a suspicious run."""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.bench_policy import BEARING_PLAY_UM, Cause, Code, Phase
from domain.torque_log import run_record


class TeardownReading(BaseModel):
    tag: Code
    witness_mark: str = Field(min_length=3, max_length=120)
    bearing_play_um: float = Field(ge=0, le=1000)
    race_dry: bool
    observation: str = Field(min_length=8, max_length=500)


class RunSeal(BaseModel):
    bag_serial: Code


def cause(reading):
    if reading.bearing_play_um >= BEARING_PLAY_UM:
        return Cause.BEARING_PLAY
    if reading.race_dry:
        return Cause.DRY_RACE
    if reading.witness_mark.casefold() != "none":
        return Cause.SURFACE_MARK
    return Cause.SOURCE_UNCONFIRMED


def inspect(conn, code, body, actor):
    run = run_record(conn, code, lock=True)
    if run["phase"] != Phase.TEAR_DOWN:
        raise DomainError(409, "Teardown evidence requires a flagged run")
    record = conn.execute(
        """
        INSERT INTO bench_teardowns(run_code,tag,witness_mark,bearing_play_um,race_dry,observation,
            likely_cause,inspected_by)
        VALUES (%(code)s,%(tag)s,%(witness_mark)s,%(bearing_play_um)s,%(race_dry)s,%(observation)s,
            %(likely_cause)s,%(actor)s) RETURNING *
        """,
        {**body.model_dump(), "code": code, "likely_cause": cause(body).value, "actor": actor},
    ).fetchone()
    conn.execute("UPDATE torque_runs SET phase='reviewed' WHERE code=%s", (code,))
    return record


def seal(conn, code, body, actor):
    run = run_record(conn, code, lock=True)
    if run["phase"] != Phase.REVIEWED:
        raise DomainError(409, "Sealing requires a recorded teardown inspection")
    investigator = conn.execute(
        "SELECT inspected_by FROM bench_teardowns WHERE run_code=%s", (code,),
    ).fetchone()
    if investigator["inspected_by"] == actor:
        raise DomainError(409, "The packer must be independent of the teardown inspector")
    pack = conn.execute(
        """
        INSERT INTO sealed_run_packets(run_code,bag_serial,sealed_by)
        VALUES (%s,%s,%s) RETURNING *
        """,
        (code, body.bag_serial, actor),
    ).fetchone()
    conn.execute("UPDATE torque_runs SET phase='sealed' WHERE code=%s", (code,))
    return pack


def dossier(conn, code):
    run = run_record(conn, code)
    record = conn.execute("SELECT * FROM bench_teardowns WHERE run_code=%s", (code,)).fetchone()
    pack = conn.execute("SELECT * FROM sealed_run_packets WHERE run_code=%s", (code,)).fetchone()
    finding = conn.execute("SELECT profile_no, profile_digest FROM torque_findings WHERE run_code=%s", (code,)).fetchone()
    profile = conn.execute(
        "SELECT profile_no FROM reference_profiles WHERE id=%s", (run["profile_id"],),
    ).fetchone()
    profile_no = finding["profile_no"] if finding else profile["profile_no"] if profile else None
    return {
        "run": code, "lubricant_batch": run["lubricant_batch"], "phase": run["phase"],
        "profile_no": profile_no,
        "profile_digest": finding["profile_digest"] if finding else None,
        "teardown": record, "packet": pack,
    }
