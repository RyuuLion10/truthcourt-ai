from __future__ import annotations

import re
from datetime import datetime

from .config import settings
from .models import Claim, FinalVerdictReport, RedTeamFeedback, RhetoricFinding, VerificationResult

ABSOLUTE_TERMS = ["完全", "一定", "百分之百", "絕對", "唯一", "保證"]
FEAR_TERMS = ["震驚", "快轉", "救命", "立即", "不要再", "太可怕"]
CONSPIRACY_TERMS = ["不敢說", "刻意隱瞞", "真相被壓下", "媒體不會報", "醫院都不敢"]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[。！？!\n]+", text)
    return [part.strip(" ，,") for part in parts if part.strip(" ，,")]


def extract_claims(text: str) -> list[Claim]:
    claims: list[Claim] = []
    for idx, sentence in enumerate(_sentences(text), start=1):
        claim_type = "一般主張"
        rationale = "句子包含可被外部來源查證的描述。"
        if any(term in sentence for term in ["醫師", "專家", "研究", "證實"]):
            claim_type = "權威引用"
            rationale = "句子提到專家或研究背書。"
        if any(term in sentence for term in ["癌症", "治療", "疫苗", "醫院"]):
            claim_type = "醫療宣稱"
            rationale = "句子涉及健康或醫療效果。"
        if any(term in sentence for term in CONSPIRACY_TERMS):
            claim_type = "陰謀暗示"
            rationale = "句子使用隱瞞、壓制等陰謀式表述。"
        claims.append(
            Claim(
                id=f"claim-{idx}",
                text=sentence,
                claim_type=claim_type,
                rationale=rationale,
            )
        )
        if len(claims) >= settings.max_claims:
            break
    if claims:
        return claims
    return [
        Claim(
            id="claim-1",
            text=text.strip(),
            claim_type="一般主張",
            rationale="找不到明確句界時，將整段文字視為單一主張。",
        )
    ]


def analyze_rhetoric(text: str) -> list[RhetoricFinding]:
    findings: list[RhetoricFinding] = []
    for term in FEAR_TERMS:
        if term in text:
            findings.append(
                RhetoricFinding(
                    label="誇張/煽動",
                    excerpt=term,
                    impact="這類措辭會提高情緒張力，促使讀者在未查證前轉傳。",
                    severity="medium",
                )
            )
    for term in ABSOLUTE_TERMS:
        if term in text:
            findings.append(
                RhetoricFinding(
                    label="絕對化說法",
                    excerpt=term,
                    impact="絕對化表述常忽略例外情況，提升誤導風險。",
                    severity="high",
                )
            )
    for term in CONSPIRACY_TERMS:
        if term in text:
            findings.append(
                RhetoricFinding(
                    label="陰謀論語氣",
                    excerpt=term,
                    impact="暗示權威機構隱匿資訊，容易削弱讀者對正式來源的信任。",
                    severity="high",
                )
            )
    if "快轉給" in text or "快轉傳" in text:
        findings.append(
            RhetoricFinding(
                label="轉傳誘導",
                excerpt="快轉給",
                impact="直接要求轉傳會增加未查證內容的擴散速度。",
                severity="medium",
            )
        )
    return findings


def verify_claims(claims: list[Claim], evidence_by_claim: dict[str, list]) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    for claim in claims:
        evidence = evidence_by_claim.get(claim.id, [])
        text = claim.text
        if not evidence:
            results.append(
                VerificationResult(
                    claim_id=claim.id,
                    verdict="insufficient",
                    confidence=28,
                    reasoning="沒有找到符合白名單來源的可靠證據，因此無法確認此主張。",
                    evidence_ids=[],
                )
            )
            continue
        if any(term in text for term in ABSOLUTE_TERMS + CONSPIRACY_TERMS):
            results.append(
                VerificationResult(
                    claim_id=claim.id,
                    verdict="contradicts",
                    confidence=74,
                    reasoning="可信來源通常不會支持絕對化或陰謀式敘述，現有證據與原主張語氣不一致。",
                    evidence_ids=[str(item.url) for item in evidence],
                )
            )
            continue
        results.append(
            VerificationResult(
                claim_id=claim.id,
                verdict="insufficient",
                confidence=52,
                reasoning="找到部分相關來源，但不足以直接支持原始主張的強烈表述。",
                evidence_ids=[str(item.url) for item in evidence],
            )
        )
    return results


def red_team_review(claims: list[Claim], verifications: list[VerificationResult]) -> list[RedTeamFeedback]:
    feedback: list[RedTeamFeedback] = []
    for verification in verifications:
        if verification.verdict == "contradicts" and verification.confidence < 80:
            feedback.append(
                RedTeamFeedback(
                    claim_id=verification.claim_id,
                    concern="目前結論偏向高風險，但證據多為間接反駁。",
                    adjustment="在最終報告中應描述為『高誤導風險』，而非直接斷言完全虛假。",
                    severity="medium",
                )
            )
        if verification.verdict == "insufficient":
            feedback.append(
                RedTeamFeedback(
                    claim_id=verification.claim_id,
                    concern="找不到證據不代表此主張必然為假。",
                    adjustment="需保留『證據不足』措辭，避免過度推論。",
                    severity="high",
                )
            )
    if not claims:
        feedback.append(
            RedTeamFeedback(
                concern="未抽出有效 claim，後續判讀可能過度依賴整段語氣。",
                adjustment="應提醒使用者重新貼上更完整或更具體的敘述。",
                severity="medium",
            )
        )
    return feedback


def judge_report(
    input_text: str,
    claims: list[Claim],
    rhetoric_findings: list[RhetoricFinding],
    evidence: list,
    verifications: list[VerificationResult],
    red_team_feedback: list[RedTeamFeedback],
) -> FinalVerdictReport:
    contradiction_count = sum(1 for item in verifications if item.verdict == "contradicts")
    insufficient_count = sum(1 for item in verifications if item.verdict == "insufficient")
    rhetoric_weight = sum(18 if item.severity == "high" else 10 for item in rhetoric_findings)
    risk_score = min(100, contradiction_count * 24 + insufficient_count * 12 + rhetoric_weight)
    risk_level = "high" if risk_score >= 70 else "medium" if risk_score >= 40 else "low"
    suspicious_points = [
        "內容使用強烈或絕對化措辭，容易放大結論。",
        "部分主張缺少明確來源、時間或專家名稱。",
    ]
    if any(claim.claim_type == "陰謀暗示" for claim in claims):
        suspicious_points.append("訊息包含陰謀式暗示，會降低內容可驗證性。")
    user_guidance = [
        "先查詢官方機構、公共衛生單位或專業事實查核網站。",
        "遇到醫療宣稱時，不要以轉傳訊息取代專業醫療建議。",
        "若內容缺乏研究名稱、醫師姓名或發布日期，應提高警覺。",
    ]
    credibility_summary = (
        "這段訊息具有較高誤導風險，主因是語氣強烈、來源不明，且現有可信證據不足以支持原文的強烈結論。"
        if risk_level == "high"
        else "這段訊息存在部分誤導風險，建議搭配更多官方來源交叉確認。"
    )
    neutral_rewrite = "有些資訊聲稱某做法可能與健康有關，但目前缺乏足夠可信來源支持其強烈結論，建議查閱官方醫療機構資訊後再判斷。"
    return FinalVerdictReport(
        input_text=input_text,
        claims=claims,
        rhetoric_findings=rhetoric_findings,
        evidence=evidence,
        verifications=verifications,
        red_team_feedback=red_team_feedback,
        risk_score=risk_score,
        risk_level=risk_level,
        credibility_summary=credibility_summary,
        suspicious_points=suspicious_points,
        user_guidance=user_guidance,
        neutral_rewrite=neutral_rewrite,
        generated_at=datetime.utcnow(),
    )
