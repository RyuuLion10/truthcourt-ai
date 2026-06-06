import pytest

import app.agents as agents
from app.models import Claim, EvidenceItem


def fake_generate_structured(prompt: str, schema: type):
    schema_name = schema.__name__
    if schema_name == "ClaimExtractionResponse":
        return schema(
            claims=[
                {
                    "text": "A viral message claims a secret cure works immediately.",
                    "claim_type": "medical claim",
                    "rationale": "The sentence makes a factual health-related claim.",
                }
            ]
        )
    if schema_name == "RhetoricAnalysisResponse":
        return schema(
            findings=[
                {
                    "label": "fear appeal",
                    "excerpt": "share before it is deleted",
                    "impact": "The wording pressures readers to react before verifying.",
                    "severity": "high",
                }
            ]
        )
    if schema_name == "VerificationResponse":
        return schema(
            verifications=[
                {
                    "claim_id": "claim-1",
                    "verdict": "insufficient",
                    "confidence": 67,
                    "reasoning": "The supplied evidence does not verify the claim.",
                }
            ]
        )
    if schema_name == "RedTeamResponse":
        return schema(
            feedback=[
                {
                    "claim_id": "claim-1",
                    "concern": "The evidence set is too thin.",
                    "adjustment": "Ask for additional independent sources before judging.",
                    "severity": "medium",
                }
            ]
        )
    if schema_name == "JudgeResponse":
        return schema(
            risk_score=72,
            risk_level="high",
            credibility_summary="The message contains high-risk claims with insufficient evidence.",
            suspicious_points=["It uses urgent wording.", "It lacks reliable sourcing."],
            user_guidance=["Check official sources.", "Do not forward before verification."],
            neutral_rewrite="A message claims a cure works, but more evidence is needed.",
        )
    raise AssertionError(f"Unexpected schema: {schema_name}")


@pytest.fixture(autouse=True)
def mock_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agents, "generate_structured", fake_generate_structured)


def test_extract_claims_uses_gemini_structured_output() -> None:
    claims = agents.extract_claims("Some viral health message that should be checked.")

    assert claims
    assert claims[0].claim_type == "medical claim"
    assert len(claims) <= 5


def test_analyze_rhetoric_uses_gemini_structured_output() -> None:
    findings = agents.analyze_rhetoric("Share before it is deleted.")

    assert findings[0].label == "fear appeal"
    assert findings[0].severity == "high"


def test_verifier_uses_gemini_structured_output() -> None:
    claims = [Claim(id="claim-1", text="A cure works immediately.", claim_type="medical claim", rationale="")]
    evidence = {
        "claim-1": [
            EvidenceItem(
                claim_id="claim-1",
                title="Official health guidance",
                source_name="cdc.gov",
                url="https://www.cdc.gov/example",
                snippet="Official guidance requires clinical evidence.",
            )
        ]
    }

    results = agents.verify_claims(claims, evidence)

    assert results[0].verdict == "insufficient"
    assert results[0].confidence == 67
    assert results[0].evidence_ids == ["https://www.cdc.gov/example"]


def test_judge_report_uses_gemini_structured_output() -> None:
    claims = [Claim(id="claim-1", text="A cure works immediately.", claim_type="medical claim", rationale="")]
    verifications = agents.verify_claims(claims, {})
    red_team = agents.red_team_review(claims, verifications)

    report = agents.judge_report("A cure works immediately.", claims, [], [], verifications, red_team)

    assert report.risk_level == "high"
    assert report.risk_score == 72
    assert report.credibility_summary


def test_agent_fails_when_gemini_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_llm_error(prompt: str, schema: type):
        raise RuntimeError("Gemini unavailable")

    monkeypatch.setattr(agents, "generate_structured", raise_llm_error)

    with pytest.raises(agents.GeminiRequiredError):
        agents.extract_claims("Some viral health message that should be checked.")
