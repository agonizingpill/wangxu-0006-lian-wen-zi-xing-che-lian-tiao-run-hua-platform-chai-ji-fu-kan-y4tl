"""Holdout batches, candidate profiles, validation and switching."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.profile_book import (
    BatchSubmission, ProfileRequest, activate_profile, add_holdout_batch, holdout_rows,
    profile_index, release_profile, submit_candidates, validate_profile,
)

router = APIRouter(prefix="/benches/{code}/revisions/{revision}", tags=["参考谱版本"])


@router.get("/holdout")
def list_holdout(code: str, revision: int, _actor=Depends(allow())):
    with transaction() as conn:
        rows = holdout_rows(conn, code, revision)
        return {
            "bench": code, "revision": revision, "count": len(rows),
            "batches": sorted({row["batch_code"] for row in rows}),
        }


@router.post("/holdout", status_code=201)
def record_holdout(code: str, revision: int, body: BatchSubmission,
                   actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return add_holdout_batch(conn, code, revision, body, actor["username"])


@router.get("/profiles")
def profiles(code: str, revision: int, _actor=Depends(allow())):
    with transaction() as conn:
        return profile_index(conn, code, revision)


@router.post("/profiles", status_code=201)
def submit_profile(code: str, revision: int, body: ProfileRequest,
                   actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return submit_candidates(conn, code, revision, body, actor["username"])


@router.get("/profiles/{profile_no}")
def profile_detail(code: str, revision: int, profile_no: int, _actor=Depends(allow())):
    with transaction() as conn:
        return release_profile(conn, code, revision, profile_no)


@router.post("/profiles/{profile_no}/validate")
def validate(code: str, revision: int, profile_no: int, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return validate_profile(conn, code, revision, profile_no, actor["username"])


@router.post("/profiles/{profile_no}/activate")
def activate(code: str, revision: int, profile_no: int, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return activate_profile(conn, code, revision, profile_no, actor["username"])
