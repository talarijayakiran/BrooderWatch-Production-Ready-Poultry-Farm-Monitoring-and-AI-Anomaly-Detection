from typing import Literal

from pydantic import BaseModel, ConfigDict


class RiskAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["insufficient_configuration"] = "insufficient_configuration"
    score: None = None
    rationale: str = (
        "No authoritative farm-specific risk thresholds are configured; "
        "no deterministic risk score can be calculated."
    )


def assess_risk() -> RiskAssessment:
    return RiskAssessment()
