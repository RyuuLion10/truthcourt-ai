from __future__ import annotations

from urllib.parse import urlparse

from ddgs import DDGS
from langsmith import traceable

from .config import settings
from .models import EvidenceItem


def domain_allowed(url: str) -> bool:
    hostname = urlparse(url).hostname or ""
    return any(hostname == domain or hostname.endswith(f".{domain}") for domain in settings.allowed_domains)


@traceable(name="Evidence Search", run_type="retriever")
def search_evidence(claim_id: str, claim_text: str, limit: int | None = None) -> list[EvidenceItem]:
    results: list[EvidenceItem] = []
    max_items = limit or settings.max_evidence_per_claim
    try:
        with DDGS() as ddgs:
            for raw in ddgs.text(claim_text, region="wt-wt", max_results=10):
                url = raw.get("href") or raw.get("url")
                if not url or not domain_allowed(url):
                    continue
                hostname = urlparse(url).hostname or "unknown"
                title = raw.get("title") or hostname
                snippet = raw.get("body") or raw.get("snippet") or ""
                results.append(
                    EvidenceItem(
                        claim_id=claim_id,
                        title=title[:180],
                        source_name=hostname,
                        url=url,
                        snippet=snippet[:300],
                    )
                )
                if len(results) >= max_items:
                    break
    except Exception:  # noqa: BLE001
        return []
    return results
