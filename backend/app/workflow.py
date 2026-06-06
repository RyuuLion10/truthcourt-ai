from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from .agents import analyze_rhetoric, extract_claims, judge_report, red_team_review, verify_claims
from .models import AgentCard, FinalVerdictReport
from .search import search_evidence


AGENT_ORDER = [
    ("claim_extractor", "Claim Extractor", "抽取可查證主張"),
    ("rhetoric_analyzer", "Rhetoric Analyzer", "辨識操弄語氣與媒體識讀風險"),
    ("evidence_searcher", "Evidence Searcher", "搜尋白名單可信來源"),
    ("evidence_verifier", "Evidence Verifier", "比對主張與證據"),
    ("red_team", "Red Team", "挑戰過度推論與偏誤"),
    ("judge", "Judge Agent", "統整最終審議報告"),
]


class WorkflowState(TypedDict, total=False):
    input_text: str
    claims: list[Any]
    rhetoric_findings: list[Any]
    evidence: list[Any]
    evidence_by_claim: dict[str, list[Any]]
    verifications: list[Any]
    red_team_feedback: list[Any]
    report: FinalVerdictReport


def build_agent_cards() -> list[AgentCard]:
    return [AgentCard(key=key, title=title, description=description) for key, title, description in AGENT_ORDER]


def build_workflow(emit_start, emit_result):
    @traceable(name="Claim Extractor Node", run_type="chain")
    def claim_node(state: WorkflowState) -> WorkflowState:
        emit_start("claim_extractor")
        claims = extract_claims(state["input_text"])
        emit_result("claim_extractor", "done", {"claims": [claim.model_dump() for claim in claims]})
        return {"claims": claims}

    @traceable(name="Rhetoric Analyzer Node", run_type="chain")
    def rhetoric_node(state: WorkflowState) -> WorkflowState:
        emit_start("rhetoric_analyzer")
        findings = analyze_rhetoric(state["input_text"])
        emit_result("rhetoric_analyzer", "done", {"rhetoric_findings": [item.model_dump() for item in findings]})
        return {"rhetoric_findings": findings}

    @traceable(name="Evidence Searcher Node", run_type="chain")
    def search_node(state: WorkflowState) -> WorkflowState:
        emit_start("evidence_searcher")
        evidence = []
        evidence_by_claim: dict[str, list[Any]] = {}
        for claim in state["claims"]:
            claim_evidence = search_evidence(claim.id, claim.text)
            evidence_by_claim[claim.id] = claim_evidence
            evidence.extend(claim_evidence)
        emit_result("evidence_searcher", "done", {"evidence": [item.model_dump(mode="json") for item in evidence]})
        return {"evidence": evidence, "evidence_by_claim": evidence_by_claim}

    @traceable(name="Evidence Verifier Node", run_type="chain")
    def verify_node(state: WorkflowState) -> WorkflowState:
        emit_start("evidence_verifier")
        verifications = verify_claims(state["claims"], state["evidence_by_claim"])
        status = "flagged" if any(item.verdict != "supports" for item in verifications) else "done"
        emit_result("evidence_verifier", status, {"verifications": [item.model_dump() for item in verifications]})
        return {"verifications": verifications}

    @traceable(name="Red Team Node", run_type="chain")
    def red_team_node(state: WorkflowState) -> WorkflowState:
        emit_start("red_team")
        feedback = red_team_review(state["claims"], state["verifications"])
        emit_result("red_team", "flagged" if feedback else "done", {"red_team_feedback": [item.model_dump() for item in feedback]})
        return {"red_team_feedback": feedback}

    @traceable(name="Judge Node", run_type="chain")
    def judge_node(state: WorkflowState) -> WorkflowState:
        emit_start("judge")
        report = judge_report(
            input_text=state["input_text"],
            claims=state["claims"],
            rhetoric_findings=state["rhetoric_findings"],
            evidence=state["evidence"],
            verifications=state["verifications"],
            red_team_feedback=state["red_team_feedback"],
        )
        emit_result("judge", "done", {"report": report.model_dump(mode="json")})
        return {"report": report}

    graph = StateGraph(WorkflowState)
    graph.add_node("claim_extractor", claim_node)
    graph.add_node("rhetoric_analyzer", rhetoric_node)
    graph.add_node("evidence_searcher", search_node)
    graph.add_node("evidence_verifier", verify_node)
    graph.add_node("red_team", red_team_node)
    graph.add_node("judge", judge_node)
    graph.add_edge(START, "claim_extractor")
    graph.add_edge("claim_extractor", "rhetoric_analyzer")
    graph.add_edge("rhetoric_analyzer", "evidence_searcher")
    graph.add_edge("evidence_searcher", "evidence_verifier")
    graph.add_edge("evidence_verifier", "red_team")
    graph.add_edge("red_team", "judge")
    graph.add_edge("judge", END)
    return graph.compile()
