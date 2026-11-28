"""Register service bays and track the current measuring fixture revision."""
from pydantic import BaseModel, Field, model_validator

from core.errors import DomainError
from domain.bench_policy import Code


class BenchRegistration(BaseModel):
    code: Code
    bay: str = Field(min_length=3, max_length=80)


class FixtureRegistration(BaseModel):
    fixture_serial: Code
    target_rpm: int = Field(ge=15, le=200)
    tension_low_n: float = Field(ge=10, le=500)
    tension_high_n: float = Field(ge=10, le=500)

    @model_validator(mode="after")
    def tension_interval(self):
        if self.tension_high_n <= self.tension_low_n:
            raise ValueError("Tension range must be increasing")
        return self


def bench(conn, code, *, lock=False):
    clause = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM service_benches WHERE code=%s" + clause, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Lubrication bench not found")
    return row


def fixture(conn, code, revision, *, lock=False):
    clause = " FOR UPDATE" if lock else ""
    result = conn.execute(
        "SELECT * FROM bench_fixtures WHERE bench_code=%s AND revision=%s" + clause,
        (code, revision),
    ).fetchone()
    if result is None:
        raise DomainError(404, "Fixture revision not found")
    return result


def register_bench(conn, body, actor):
    return conn.execute(
        "INSERT INTO service_benches(code,bay,registered_by) VALUES (%s,%s,%s) RETURNING *",
        (body.code, body.bay, actor),
    ).fetchone()


def register_fixture(conn, code, body, actor):
    current = bench(conn, code, lock=True)
    revision = current["latest_revision"] + 1
    row = conn.execute(
        """
        INSERT INTO bench_fixtures(bench_code,revision,fixture_serial,target_rpm,tension_low_n,
            tension_high_n,created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *
        """,
        (code, revision, body.fixture_serial, body.target_rpm, body.tension_low_n, body.tension_high_n, actor),
    ).fetchone()
    conn.execute("UPDATE service_benches SET latest_revision=%s WHERE code=%s", (revision, code))
    return row
