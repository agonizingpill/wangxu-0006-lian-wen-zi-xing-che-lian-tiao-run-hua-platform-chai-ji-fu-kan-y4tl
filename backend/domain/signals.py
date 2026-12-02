"""Physical measurement contracts and ratio features common to bench traces."""
from pydantic import BaseModel, Field, model_validator

from core.errors import DomainError
from domain.bench_policy import RPM_FRACTION


class TorqueSignal(BaseModel):
    rpm: int = Field(ge=1, le=300)
    tension_n: float = Field(ge=1, le=550)
    start_nm: float = Field(gt=0, le=5)
    steady_nm: float = Field(gt=0, le=5)
    ripple_nm: float = Field(gt=0, le=5)

    @model_validator(mode="after")
    def physical_limit(self):
        if self.start_nm < self.steady_nm or self.ripple_nm >= self.steady_nm:
            raise ValueError("Start torque must exceed steady torque and ripple must be smaller than steady torque")
        return self


def check_conditions(setting, trace):
    rpm = trace["rpm"] if isinstance(trace, dict) else trace.rpm
    tension = trace["tension_n"] if isinstance(trace, dict) else trace.tension_n
    if abs(rpm - setting["target_rpm"]) > setting["target_rpm"] * RPM_FRACTION:
        raise DomainError(409, "RPM is outside the fixture reference band")
    if not setting["tension_low_n"] <= tension <= setting["tension_high_n"]:
        raise DomainError(409, "Chain tension is outside the fixture reference band")


def feature_vector(row):
    running = row["steady_nm"]
    return [row["tension_n"], running, row["start_nm"] - running, row["ripple_nm"] / running]
