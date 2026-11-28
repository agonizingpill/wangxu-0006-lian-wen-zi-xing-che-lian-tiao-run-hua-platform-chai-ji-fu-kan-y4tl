"""Tolerance rules for fixture calibration and anomaly triage."""
from enum import StrEnum
from typing import Annotated

from pydantic import StringConstraints


Code = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=3, max_length=50, pattern=r"^[A-Z][A-Z0-9-]+$",
)]
MIN_TRACES = 24
MIN_REFERENCE_BATCHES = 2
RPM_FRACTION = 0.10
BEARING_PLAY_UM = 80.0


class Phase(StrEnum):
    QUEUED = "queued"
    ROUTINE = "routine"
    TEAR_DOWN = "tear_down"
    REVIEWED = "reviewed"
    SEALED = "sealed"


class Cause(StrEnum):
    BEARING_PLAY = "bearing_play"
    DRY_RACE = "dry_race"
    SURFACE_MARK = "surface_mark"
    SOURCE_UNCONFIRMED = "source_unconfirmed"
