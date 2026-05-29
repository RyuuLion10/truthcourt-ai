from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class AgentStatus(str, Enum):
    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FLAGGED = "flagged"


class Claim(BaseModel):
    id: str
    text: str
    claim_type: str
    rationale: str


class RhetoricFinding(BaseModel):
    label: str
    excerpt: str
    impact: str
    severity: Literal["low", "medium", "high"]


class EvidenceItem(BaseModel):
    claim_id: str
    title: str
    source_name: str
    url: HttpUrl
    snippet: str
    published_hint: str | None = None
    whitelisted: bool = True


class VerificationResult(BaseModel):
    claim_id: str
    verdict: Literal["supports", "contradicts", "insufficient"]
    confidence: int = Field(ge=0, le=100)
    reasoning: str
    evidence_ids: list[str] = Field(default_factory=list)


class RedTeamFeedback(BaseModel):
    claim_id: str | None = None
    concern: str
    adjustment: str
    severity: Literal["low", "medium", "high"]


class FinalVerdictReport(BaseModel):
    input_text: str
    claims: list[Claim]
    rhetoric_findings: list[RhetoricFinding]
    evidence: list[EvidenceItem]
    verifications: list[VerificationResult]
    red_team_feedback: list[RedTeamFeedback]
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    credibility_summary: str
    suspicious_points: list[str]
    user_guidance: list[str]
    neutral_rewrite: str
    generated_at: datetime


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=10, max_length=4000)


class AnalyzeAcceptedResponse(BaseModel):
    job_id: str
    status: str


class AgentCard(BaseModel):
    key: str
    title: str
    description: str
    status: AgentStatus = AgentStatus.WAITING
    summary: str | None = None


class JobSnapshot(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    created_at: datetime
    report: FinalVerdictReport | None = None
    agents: list[AgentCard]
    error: str | None = None


class SseEnvelope(BaseModel):
    event: Literal["agent_started", "agent_result", "progress", "final_report", "error"]
    data: dict
