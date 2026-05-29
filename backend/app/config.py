from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Settings:
    allowed_domains: list[str] = field(
        default_factory=lambda: [
            "who.int",
            "cdc.gov",
            "nih.gov",
            "fda.gov",
            "hpa.gov.tw",
            "gov.tw",
            "factcheckcenter.org",
            "tfc-taiwan.org.tw",
            "reuters.com",
            "apnews.com",
            "nytimes.com",
            "bbc.com",
        ]
    )
    max_claims: int = 5
    max_evidence_per_claim: int = 3


settings = Settings()
