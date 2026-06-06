from __future__ import annotations

import json
import os
from typing import TypeVar

from google import genai
from langsmith import traceable
from langsmith.wrappers import wrap_gemini
from pydantic import BaseModel

from .config import settings

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_client: genai.Client | None = None


def get_client() -> genai.Client | None:
    global _client
    if not settings.gemini_api_key:
        return None
    if _client is None:
        client = genai.Client(api_key=settings.gemini_api_key)
        if settings.langsmith_tracing and settings.langsmith_api_key:
            client = wrap_gemini(
                client,
                tracing_extra={
                    "tags": ["truthcourt", "gemini"],
                    "metadata": {
                        "integration": "google-genai",
                        "provider": "gemini",
                        "model": settings.gemini_model,
                    },
                },
            )
        _client = client
    return _client


@traceable(name="Gemini Structured Generation", run_type="llm")
def generate_structured(prompt: str, schema: type[SchemaT]) -> SchemaT:
    if os.getenv("PYTEST_CURRENT_TEST"):
        raise RuntimeError("LLM disabled during pytest")
    client = get_client()
    if client is None:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_json_schema": schema.model_json_schema(),
        },
    )
    return schema.model_validate(json.loads(response.text))
