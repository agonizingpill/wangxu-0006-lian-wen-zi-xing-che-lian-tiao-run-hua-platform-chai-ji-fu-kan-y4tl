"""Manage workshop benches and instrument fixture amendments."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.bench_registry import (
    BenchRegistration, FixtureRegistration, bench, fixture, register_bench, register_fixture,
)

router = APIRouter(prefix="/benches", tags=["润滑台"])


@router.get("")
def list_benches(_actor=Depends(allow())):
    with transaction() as conn:
        return {"benches": conn.execute(
            """
            SELECT b.*, f.fixture_serial, f.target_rpm, f.frozen_at
            FROM service_benches b LEFT JOIN bench_fixtures f
            ON (f.bench_code,f.revision)=(b.code,b.latest_revision) ORDER BY b.code
            """
        ).fetchall()}


@router.post("", status_code=201)
def create_bench(data: BenchRegistration, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return register_bench(conn, data, actor["username"])


@router.get("/{code}")
def get_bench(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        unit = bench(conn, code)
        unit["revisions"] = conn.execute(
            "SELECT * FROM bench_fixtures WHERE bench_code=%s ORDER BY revision DESC", (code,),
        ).fetchall()
        return unit


@router.get("/{code}/revisions/{revision}")
def get_revision(code: str, revision: int, _actor=Depends(allow())):
    with transaction() as conn:
        return fixture(conn, code, revision)


@router.post("/{code}/revisions", status_code=201)
def create_revision(code: str, data: FixtureRegistration, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return register_fixture(conn, code, data, actor["username"])
