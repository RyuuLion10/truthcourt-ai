from __future__ import annotations

from datetime import datetime
from typing import Literal

from langsmith import traceable
from pydantic import BaseModel, Field

from .config import settings
from .llm import generate_structured
from .models import Claim, FinalVerdictReport, RedTeamFeedback, RhetoricFinding, VerificationResult

ABSOLUTE_TERMS = ["完全", "一定", "百分之百", "絕對", "唯一", "保證"]
FEAR_TERMS = ["震驚", "快轉", "救命", "立即", "不要再", "太可怕"]
CONSPIRACY_TERMS = ["不敢說", "刻意隱瞞", "真相被壓下", "媒體不會報", "醫院都不敢"]


class ClaimExtractionItem(BaseModel):
    text: str = Field(description="從原文抽出的可查證主張，應保留原意。")
    claim_type: str = Field(description="例如醫療宣稱、權威引用、陰謀暗示、統計數據、政策主張。")
    rationale: str = Field(description="簡短說明為何此句值得查證。")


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


def _fallback_claims(text: str) -> list[Claim]:
    fragments = [part.strip(" ，,") for part in text.replace("！", "。").replace("?", "。").replace("!", "。").split("。") if part.strip(" ，,")]
    claims = []
    for idx, sentence in enumerate(fragments[: settings.max_claims], start=1):
        claim_type = "一般主張"
        if any(term in sentence for term in ["醫師", "專家", "研究", "證實"]):
            claim_type = "權威引用"
        if any(term in sentence for term in ["癌症", "治療", "疫苗", "醫院"]):
            claim_type = "醫療宣稱"
        if any(term in sentence for term in CONSPIRACY_TERMS):
            claim_type = "陰謀暗示"
        claims.append(Claim(id=f"claim-{idx}", text=sentence, claim_type=claim_type, rationale="以規則模式抽取的可查證主張。"))
    return claims or [Claim(id="claim-1", text=text.strip(), claim_type="一般主張", rationale="整段文字視為單一主張。")]


@traceable(name="Claim Extractor", run_type="chain")
def extract_claims(text: str) -> list[Claim]:
    try:
        response = generate_structured(
            f"""
你是 TruthCourt AI 的 Claim Extractor。
所有輸出都必須使用繁體中文。
請將下列繁體中文訊息拆成 1 到 {settings.max_claims} 個可查證 claims。
只保留可驗證或值得查核的主張，不要抽取純情緒字句。

輸入訊息：
{text}
""".strip(),
            ClaimExtractionResponse,
        )
        claims = [
            Claim(id=f"claim-{idx}", text=item.text, claim_type=item.claim_type, rationale=item.rationale)
            for idx, item in enumerate(response.claims[: settings.max_claims], start=1)
        ]
        return claims or _fallback_claims(text)
    except Exception:  # noqa: BLE001
        return _fallback_claims(text)


@traceable(name="Rhetoric Analyzer", run_type="chain")
def analyze_rhetoric(text: str) -> list[RhetoricFinding]:
    try:
        response = generate_structured(
            f"""
你是 TruthCourt AI 的 Rhetoric Analyzer。
所有輸出都必須使用繁體中文。
請分析下列訊息是否使用誇張語氣、恐懼煽動、陰謀論語氣、絕對化說法、轉傳誘導、以偏概全。
你只分析表達方式，不直接判定真假。

輸入訊息：
{text}
""".strip(),
            RhetoricAnalysisResponse,
        )
        return [RhetoricFinding(**item.model_dump()) for item in response.findings]
    except Exception:  # noqa: BLE001
        findings: list[RhetoricFinding] = []
        for term in FEAR_TERMS:
            if term in text:
                findings.append(RhetoricFinding(label="誇張/煽動", excerpt=term, impact="提高情緒張力並促進未查證轉傳。", severity="medium"))
        for term in ABSOLUTE_TERMS:
            if term in text:
                findings.append(RhetoricFinding(label="絕對化說法", excerpt=term, impact="忽略例外情況，提升誤導風險。", severity="high"))
        for term in CONSPIRACY_TERMS:
            if term in text:
                findings.append(RhetoricFinding(label="陰謀論語氣", excerpt=term, impact="削弱讀者對正式來源的信任。", severity="high"))
        if "快轉給" in text or "快轉傳" in text:
            findings.append(RhetoricFinding(label="轉傳誘導", excerpt="快轉給", impact="增加未查證內容擴散。", severity="medium"))
        return findings


@traceable(name="Evidence Verifier", run_type="chain")
def verify_claims(claims: list[Claim], evidence_by_claim: dict[str, list]) -> list[VerificationResult]:
    try:
        claim_blocks = []
        for claim in claims:
            evidence = evidence_by_claim.get(claim.id, [])
            evidence_text = "\n".join(
                f"- 標題：{item.title}\n  來源：{item.source_name}\n  摘要：{item.snippet}\n  URL：{item.url}"
                for item in evidence
            ) or "- 無白名單證據"
            claim_blocks.append(
                f"Claim ID: {claim.id}\nClaim: {claim.text}\nType: {claim.claim_type}\nEvidence:\n{evidence_text}"
            )
        response = generate_structured(
            f"""
你是 TruthCourt AI 的 Evidence Verifier。
所有輸出都必須使用繁體中文。
請根據每個 claim 搭配的可信來源摘要，判斷其與證據的關係。
只能輸出 supports、contradicts、insufficient 三種 verdict。
若找不到足夠證據，請用 insufficient，不要過度推論。

以下是待判斷內容：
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
    except Exception:  # noqa: BLE001
        results: list[VerificationResult] = []
        for claim in claims:
            evidence = evidence_by_claim.get(claim.id, [])
            if not evidence:
                results.append(VerificationResult(claim_id=claim.id, verdict="insufficient", confidence=28, reasoning="沒有找到符合白名單來源的可靠證據，因此無法確認此主張。", evidence_ids=[]))
            elif any(term in claim.text for term in ABSOLUTE_TERMS + CONSPIRACY_TERMS):
                results.append(VerificationResult(claim_id=claim.id, verdict="contradicts", confidence=74, reasoning="現有可信來源與原主張的絕對化或陰謀式語氣不一致。", evidence_ids=[str(item.url) for item in evidence]))
            else:
                results.append(VerificationResult(claim_id=claim.id, verdict="insufficient", confidence=52, reasoning="找到部分相關來源，但不足以支持原始主張的強烈表述。", evidence_ids=[str(item.url) for item in evidence]))
        return results


@traceable(name="Red Team Agent", run_type="chain")
def red_team_review(claims: list[Claim], verifications: list[VerificationResult]) -> list[RedTeamFeedback]:
    try:
        response = generate_structured(
            f"""
你是 TruthCourt AI 的 Red Team Agent。
所有輸出都必須使用繁體中文。
你的工作是挑戰前面查核流程可能出現的過度推論、來源偏誤，或把「找不到證據」誤判成「一定是假的」。

Claims:
{[claim.model_dump() for claim in claims]}

Verifications:
{[verification.model_dump() for verification in verifications]}
""".strip(),
            RedTeamResponse,
        )
        return [RedTeamFeedback(**item.model_dump()) for item in response.feedback]
    except Exception:  # noqa: BLE001
        feedback: list[RedTeamFeedback] = []
        for verification in verifications:
            if verification.verdict == "contradicts" and verification.confidence < 80:
                feedback.append(RedTeamFeedback(claim_id=verification.claim_id, concern="目前結論偏向高風險，但證據多為間接反駁。", adjustment="在最終報告中應描述為高誤導風險，而非直接斷言完全虛假。", severity="medium"))
            if verification.verdict == "insufficient":
                feedback.append(RedTeamFeedback(claim_id=verification.claim_id, concern="找不到證據不代表此主張必然為假。", adjustment="需保留證據不足措辭，避免過度推論。", severity="high"))
        return feedback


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
你是 TruthCourt AI 的 Judge Agent。
所有輸出都必須使用繁體中文。
請綜合 claims、語氣分析、證據判斷與 red team 提醒，輸出一份中立的最終結論。
不要直接斷言假新聞，請以誤導風險、證據充分性、媒體識讀建議來表達。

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
        risk_score = response.risk_score
        risk_level = response.risk_level
        credibility_summary = response.credibility_summary
        suspicious_points = response.suspicious_points
        user_guidance = response.user_guidance
        neutral_rewrite = response.neutral_rewrite
    except Exception:  # noqa: BLE001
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
