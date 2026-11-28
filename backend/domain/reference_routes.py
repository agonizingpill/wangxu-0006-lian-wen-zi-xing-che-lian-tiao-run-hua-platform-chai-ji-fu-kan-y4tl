"""Load known-good reference batches and freeze them before use."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.access import allow
from core.db import transaction
from domain.bench_policy import Code
from domain.bench_registry import fixture
from domain.reference_book import ReferenceTrace, add_reference_batch, freeze, reference_rows

router = APIRouter(prefix="/benches/{code}/revisions/{revision}", tags=["参考批力矩谱"])


class ReferenceBatch(BaseModel):
    batch_code: Code
    traces: list[ReferenceTrace] = Field(min_length=1, max_length=150)


@router.get("/references")
def calibration(code: str, revision: int, _actor=Depends(allow())):
    with transaction() as conn:
        locked = fixture(conn, code, revision)["frozen_at"] is not None
        traces = reference_rows(conn, code, revision)
        batches = sorted({row["batch_code"] for row in traces})
        return {"bench": code, "revision": revision, "frozen": locked, "count": len(traces), "batches": batches,
                "trace_preview": traces[:4]}


@router.post("/references", status_code=201)
def record_references(code: str, revision: int, data: ReferenceBatch, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return add_reference_batch(conn, code, revision, data.batch_code, data.traces, actor["username"])


@router.post("/freeze")
def freeze_fixture(code: str, revision: int, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return freeze(conn, code, revision, actor["username"])
