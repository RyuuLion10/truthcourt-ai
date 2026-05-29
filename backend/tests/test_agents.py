from app.agents import analyze_rhetoric, extract_claims, judge_report, red_team_review, verify_claims
from app.models import Claim


def test_extract_claims_limits_and_types() -> None:
    text = "某醫師證實每天喝檸檬水可以完全預防癌症。醫院都不敢說。快轉給家人。"
    claims = extract_claims(text)
    assert claims
    assert claims[0].claim_type == "醫療宣稱"
    assert len(claims) <= 5


def test_analyze_rhetoric_flags_absolute_and_conspiracy_terms() -> None:
    findings = analyze_rhetoric("震驚！這方法完全有效，醫院都不敢說，快轉給家人")
    labels = {item.label for item in findings}
    assert "誇張/煽動" in labels
    assert "絕對化說法" in labels
    assert "陰謀論語氣" in labels


def test_verifier_distinguishes_insufficient() -> None:
    claims = [Claim(id="claim-1", text="這說法完全有效", claim_type="一般主張", rationale="")]
    results = verify_claims(claims, {})
    assert results[0].verdict == "insufficient"


def test_judge_report_builds_complete_output() -> None:
    claims = [Claim(id="claim-1", text="某療法有效", claim_type="醫療宣稱", rationale="")]
    verifications = verify_claims(claims, {})
    red_team = red_team_review(claims, verifications)
    report = judge_report("某療法有效", claims, [], [], verifications, red_team)
    assert report.risk_level in {"low", "medium", "high"}
    assert report.credibility_summary
