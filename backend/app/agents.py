from __future__ import annotations

from datetime import datetime
from typing import Literal

from langsmith import traceable
from pydantic import BaseModel, Field

from .config import settings
from .llm import generate_structured
from .models import Claim, FinalVerdictReport, RedTeamFeedback, RhetoricFinding, VerificationResult


class ClaimExtractionItem(BaseModel):
    text: str = Field(description="A factual claim extracted from the original message.")
    claim_type: str = Field(description="The type of claim, such as medical, policy, statistic, authority quote, or conspiracy hint.")
    rationale: str = Field(description="Why this sentence should be treated as a verifiable claim.")


class ClaimExtractionResponse(BaseModel):
    claims: list[ClaimExtractionItem]


class RhetoricFindingItem(BaseModel):
    label: str
    excerpt: str
    impact: str
    severity: Literal["low", "medium", "high"]


class RhetoricAnalysisResponse(BaseModel):
    findings: list[RhetoricFindingItem]


class VerificationItem(BaseModel):
    claim_id: str
    verdict: Literal["supports", "contradicts", "insufficient"]
    confidence: int = Field(ge=0, le=100)
    reasoning: str


class VerificationResponse(BaseModel):
    verifications: list[VerificationItem]


class RedTeamItem(BaseModel):
    claim_id: str | None = None
    concern: str
    adjustment: str
    severity: Literal["low", "medium", "high"]


class RedTeamResponse(BaseModel):
    feedback: list[RedTeamItem]


class JudgeResponse(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    credibility_summary: str
    suspicious_points: list[str]
    user_guidance: list[str]
    neutral_rewrite: str


class GeminiRequiredError(RuntimeError):
    """Raised when an agent cannot complete the required Gemini judgment."""


def _raise_gemini_required(agent_name: str, exc: Exception) -> None:
    raise GeminiRequiredError(f"{agent_name} requires a successful Gemini API response") from exc


@traceable(name="Claim Extractor", run_type="chain")
def extract_claims(text: str) -> list[Claim]:
    try:
        response = generate_structured(
            f"""
You are TruthCourt AI's Claim Extractor.
Extract 1 to {settings.max_claims} factual, checkable claims from the user message.
Keep the original meaning, avoid adding new facts, and explain why each claim needs verification.

User message:
{text}
""".strip(),
            ClaimExtractionResponse,
        )
        claims = [
            Claim(id=f"claim-{idx}", text=item.text, claim_type=item.claim_type, rationale=item.rationale)
            for idx, item in enumerate(response.claims[: settings.max_claims], start=1)
        ]
        if not claims:
            raise GeminiRequiredError("Claim Extractor returned no claims")
        return claims
    except Exception as exc:  # noqa: BLE001
        _raise_gemini_required("Claim Extractor", exc)


@traceable(name="Rhetoric Analyzer", run_type="chain")
def analyze_rhetoric(text: str) -> list[RhetoricFinding]:
    try:
        response = generate_structured(
            f"""
You are TruthCourt AI's Rhetoric Analyzer.
Identify rhetorical risk signals in the message, such as fear appeal, urgency pressure,
absolute wording, authority manipulation, conspiracy framing, or misleading emotional framing.
Return an empty findings list if no meaningful rhetoric risk is found.

User message:
{text}
""".strip(),
            RhetoricAnalysisResponse,
        )
        return [RhetoricFinding(**item.model_dump()) for item in response.findings]
    except Exception as exc:  # noqa: BLE001
        _raise_gemini_required("Rhetoric Analyzer", exc)


@traceable(name="Evidence Verifier", run_type="chain")
def verify_claims(claims: list[Claim], evidence_by_claim: dict[str, list]) -> list[VerificationResult]:
    try:
        claim_blocks = []
        for claim in claims:
            evidence = evidence_by_claim.get(claim.id, [])
            evidence_text = "\n".join(
                f"- Title: {item.title}\n  Source: {item.source_name}\n  Snippet: {item.snippet}\n  URL: {item.url}"
                for item in evidence
            ) or "- No trusted evidence found."
            claim_blocks.append(
                f"Claim ID: {claim.id}\nClaim: {claim.text}\nType: {claim.claim_type}\nEvidence:\n{evidence_text}"
            )
        response = generate_structured(
            f"""
You are TruthCourt AI's Evidence Verifier.
For each claim, decide whether the trusted evidence supports it, contradicts it, or is insufficient.
Use "insufficient" when the evidence does not directly verify the exact claim.
Return one verification for every claim ID.

Claims and evidence:
{chr(10).join(claim_blocks)}
""".strip(),
            VerificationResponse,
        )
        results = []
        for item in response.verifications:
            evidence = evidence_by_claim.get(item.claim_id, [])
            results.append(
                VerificationResult(
                    claim_id=item.claim_id,
                    verdict=item.verdict,
                    confidence=item.confidence,
                    reasoning=item.reasoning,
                    evidence_ids=[str(ev.url) for ev in evidence],
                )
            )
        return results
    except Exception as exc:  # noqa: BLE001
        _raise_gemini_required("Evidence Verifier", exc)


@traceable(name="Red Team Agent", run_type="chain")
def red_team_review(claims: list[Claim], verifications: list[VerificationResult]) -> list[RedTeamFeedback]:
    try:
        response = generate_structured(
            f"""
You are TruthCourt AI's Red Team Agent.
Challenge the current verification results. Look for weak evidence, overconfident conclusions,
missing context, ambiguity, or claims that need more independent sources.
Return an empty feedback list only if there are no meaningful concerns.

Claims:
{[claim.model_dump() for claim in claims]}

Verifications:
{[verification.model_dump() for verification in verifications]}
""".strip(),
            RedTeamResponse,
        )
        return [RedTeamFeedback(**item.model_dump()) for item in response.feedback]
    except Exception as exc:  # noqa: BLE001
        _raise_gemini_required("Red Team", exc)


@traceable(name="Judge Agent", run_type="chain")
def judge_report(
    input_text: str,
    claims: list[Claim],
    rhetoric_findings: list[RhetoricFinding],
    evidence: list,
    verifications: list[VerificationResult],
    red_team_feedback: list[RedTeamFeedback],
) -> FinalVerdictReport:
    try:
        response = generate_structured(
            f"""
You are TruthCourt AI's Judge Agent.
Synthesize the extracted claims, rhetoric findings, trusted evidence, verification results,
and red-team feedback into a final user-facing credibility report.
Do not claim certainty beyond the evidence. Give practical verification guidance.

Claims:
{[claim.model_dump() for claim in claims]}

Rhetoric Findings:
{[item.model_dump() for item in rhetoric_findings]}

Evidence:
{[item.model_dump(mode="json") for item in evidence]}

Verifications:
{[item.model_dump() for item in verifications]}

Red Team:
{[item.model_dump() for item in red_team_feedback]}

Original Text:
{input_text}
""".strip(),
            JudgeResponse,
        )
    except Exception as exc:  # noqa: BLE001
        _raise_gemini_required("Judge Agent", exc)

    return FinalVerdictReport(
        input_text=input_text,
        claims=claims,
        rhetoric_findings=rhetoric_findings,
        evidence=evidence,
        verifications=verifications,
        red_team_feedback=red_team_feedback,
        risk_score=response.risk_score,
        risk_level=response.risk_level,
        credibility_summary=response.credibility_summary,
        suspicious_points=response.suspicious_points,
        user_guidance=response.user_guidance,
        neutral_rewrite=response.neutral_rewrite,
        generated_at=datetime.utcnow(),
    )
