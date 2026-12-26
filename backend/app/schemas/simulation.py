from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DiversionCoefficients(BaseModel):
    b0: float = -2.0
    b1: float = 3.0
    b2: float = 2.0
    b3: float = 0.02
    b4: float = 1.5


class DHIWeights(BaseModel):
    w1: float = Field(default=0.5, ge=0.0, le=1.0)
    w2: float = Field(default=0.3, ge=0.0, le=1.0)
    w3: float = Field(default=0.2, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def check_sum_to_one(self) -> "DHIWeights":
        if abs((self.w1 + self.w2 + self.w3) - 1.0) > 1e-6:
            raise ValueError("Weights w1, w2, and w3 must sum to 1.0")
        return self


class DiversionSimulationRequest(BaseModel):
    parcel_ulpins: list[str] = Field(min_length=1, max_length=500)
    coefficients: DiversionCoefficients = Field(default_factory=DiversionCoefficients)
    workspace_id: UUID | None = None


class DHISimulationRequest(BaseModel):
    parcel_ulpins: list[str] = Field(min_length=1, max_length=500)
    weights: DHIWeights = Field(default_factory=DHIWeights)
    workspace_id: UUID | None = None


class SimulationQueuedResponse(BaseModel):
    run_id: UUID
    status: str


class SimulationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: UUID
    model: str
    status: str
    parameters: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
