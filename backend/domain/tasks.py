"""Dispatch work from the durable torque-analysis queue."""
from core.errors import DomainError
from domain.torque_log import classify_run


def run(conn, kind, payload):
    if kind == "grade_torque_profile":
        return classify_run(conn, payload["code"])
    raise DomainError(422, "Unknown lubrication bench job")
