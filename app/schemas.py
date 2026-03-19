from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProcessRequest(BaseModel):
    request: str = Field(..., description="Natural language user request")


class Step(BaseModel):
    id: str = Field(..., description="Unique step identifier, e.g. 'step_1'")
    tool: Literal["cancel_order", "send_email"] = Field(
        ..., description="Name of the tool to invoke"
    )
    params: dict = Field(
        default_factory=dict, description="Keyword arguments for the tool"
    )
    depends_on: list[str] = Field(
        default_factory=list,
        description="IDs of steps that must complete before this one",
    )


class StepResult(BaseModel):
    step_id: str
    tool: str
    status: Literal["pending", "running", "completed", "failed", "skipped"] = "pending"
    result: dict | None = None
    error: str | None = None
    duration_ms: float | None = None


class ProcessResponse(BaseModel):
    request_id: str = Field(..., description="UUID for this request")
    success: bool
    message: str
    steps: list[StepResult] = Field(default_factory=list)
