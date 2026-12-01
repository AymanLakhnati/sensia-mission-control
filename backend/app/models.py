"""Pydantic models: stored records and the arguments of every tool."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Risk = Literal["read", "write", "escalate"]
ApprovalStatus = Literal["pending", "approved", "rejected", "executed", "failed"]
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Approval(BaseModel):
    id: str
    run_id: str | None = None
    tool: str
    args: dict[str, Any]
    status: ApprovalStatus
    result: dict[str, Any] | None = None
    review: dict[str, Any] | None = None  # compliance verdict shown on the approval card
    created_at: str
    decided_at: str | None = None
    executed_at: str | None = None


class ToolArgs(BaseModel):
    """Base for tool arguments: reject unknown fields, trim whitespace."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --- read tools ---


class AuditWebsiteArgs(ToolArgs):
    url: str = Field(min_length=4, max_length=2000, description="Page to audit")


class CrmLookupArgs(ToolArgs):
    query: str = Field(min_length=2, max_length=200, description="Company, domain or email")


class GetPlaybookArgs(ToolArgs):
    topic: Literal["qualification", "services", "tone", "all"] = "all"


class QueryKpisArgs(ToolArgs):
    client: str = Field(min_length=2)
    start: date
    end: date

    @model_validator(mode="after")
    def check_range(self) -> "QueryKpisArgs":
        if self.start > self.end:
            raise ValueError("start must be on or before end")
        return self


class CompetitorSnapshotArgs(ToolArgs):
    urls: list[str] = Field(min_length=1, max_length=2, description="Competitor homepages")


class ScoreLeadArgs(ToolArgs):
    budget_aed_monthly: int | None = Field(default=None, ge=0, description="Null if not stated")
    live_business: bool
    clear_need: bool
    decision_maker: bool
    uae_or_europe_growth: bool


# --- write tools ---


class CreateCrmDealArgs(ToolArgs):
    company: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(min_length=2, max_length=200)
    contact_email: str = Field(pattern=EMAIL_PATTERN)
    value_aed_monthly: int = Field(ge=0)
    stage: Literal["Discovery call", "Qualified"]
    score: int = Field(ge=0, le=100)
    notes: str = Field(default="", max_length=4000)


class SendEmailArgs(ToolArgs):
    to: str = Field(pattern=EMAIL_PATTERN)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)


class PostReportArgs(ToolArgs):
    channel: str = Field(min_length=2, max_length=80, description="e.g. #atlas-home")
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)


class ScheduleFollowupArgs(ToolArgs):
    contact_email: str = Field(pattern=EMAIL_PATTERN)
    due_date: date
    note: str = Field(min_length=1, max_length=2000)


# --- escalation ---


class EscalateArgs(ToolArgs):
    reason: str = Field(min_length=5, max_length=2000)
    priority: Literal["low", "medium", "high"] = "medium"
