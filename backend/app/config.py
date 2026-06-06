from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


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
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    langsmith_api_key: str | None = os.getenv("LANGSMITH_API_KEY")
    langsmith_project: str = os.getenv("LANGSMITH_PROJECT", "truthcourt-ai")
    langsmith_tracing: bool = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
    langsmith_endpoint: str | None = os.getenv("LANGSMITH_ENDPOINT")


settings = Settings()
