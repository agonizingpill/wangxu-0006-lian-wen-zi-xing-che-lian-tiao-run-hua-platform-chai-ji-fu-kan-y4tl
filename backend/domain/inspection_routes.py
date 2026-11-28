"""Independent teardown and packet seal actions."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.tear_down import RunSeal, TeardownReading, dossier, inspect, seal

router = APIRouter(prefix="/runs/{code}", tags=["拆机复勘"])


@router.get("/case")
def get_case(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        return dossier(conn, code)


@router.post("/teardown", status_code=201)
def record_case(code: str, body: TeardownReading, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return inspect(conn, code, body, actor["username"])


@router.post("/seal", status_code=201)
def seal_case(code: str, body: RunSeal, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return seal(conn, code, body, actor["username"])
