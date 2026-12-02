"""Expose bench calibration, observations and teardown APIs."""
from fastapi import APIRouter

from domain import fixture_routes, inspection_routes, profile_routes, reference_routes, run_routes

router = APIRouter()
for module in (fixture_routes, profile_routes, reference_routes, run_routes, inspection_routes):
    router.include_router(module.router)
