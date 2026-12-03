"""Configurable LLM providers. Each converts an instruction + context into a PlannerOutput.

The model only ever returns JSON matching PlannerOutput; every operation inside it is validated
again by ai.ops before it touches a plan. Nothing an LLM returns is ever executed as code.
"""
from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..config import get_settings

log = logging.getLogger(__name__)


class OpCall(BaseModel):
    op: str = Field(description="operation name from the documented list")
    args_json: str = Field(description="JSON object with the operation arguments, e.g. {\"enabled\": true}")


class SceneNote(BaseModel):
    index: int
    description: str
    caption_text: str | None = None


class PlannerOutput(BaseModel):
    reply: str = Field(description="Short, friendly message to the user explaining the edit plan or the changes")
    operations: list[OpCall] = Field(default_factory=list)
    scene_notes: list[SceneNote] = Field(default_factory=list, description="optional storyboard descriptions per scene index")


class ProviderError(RuntimeError):
    pass


class BaseProvider:
    name = "base"
    model = ""

    def plan(self, system: str, user: str) -> PlannerOutput:  # pragma: no cover - interface
        raise NotImplementedError


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        import anthropic

        self.model = model
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=120, max_retries=2)

    def plan(self, system: str, user: str) -> PlannerOutput:
        anthropic = self._anthropic
        kwargs = dict(model=self.model, max_tokens=16000, system=system,
                      messages=[{"role": "user", "content": user}], output_format=PlannerOutput)
        try:
            try:
                # Server-side fallback keeps the request alive if the primary model declines.
                resp = self.client.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
            except (TypeError, anthropic.BadRequestError) as e:
                log.warning("anthropic fallbacks unavailable (%s); retrying without", e)
                resp = self.client.messages.parse(**kwargs)
        except anthropic.AuthenticationError as e:
            raise ProviderError("Anthropic API key was rejected — check ANTHROPIC_API_KEY") from e
        except anthropic.RateLimitError as e:
            raise ProviderError("Anthropic rate limit reached — try again shortly") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"Anthropic API error {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderError("Could not reach the Anthropic API") from e
        if resp.stop_reason == "refusal":
            raise ProviderError("The model declined this request")
        if resp.stop_reason == "max_tokens":
            raise ProviderError("The model response was cut off")
        out = resp.parsed_output
        if out is None:
            raise ProviderError("The model returned no structured output")
        return out


class OpenAICompatProvider(BaseProvider):
    """OpenAI Chat Completions-compatible endpoint (OpenAI, Ollama's /v1, LM Studio, vLLM...)."""

    def __init__(self, name: str, base_url: str, model: str, api_key: str = ""):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def plan(self, system: str, user: str) -> PlannerOutput:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        schema_hint = json.dumps(PlannerOutput.model_json_schema())
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system + "\n\nRespond with ONLY a JSON object matching this JSON schema:\n" + schema_hint},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=180)
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach {self.name} at {self.base_url}") from e
        if r.status_code == 401:
            raise ProviderError(f"{self.name} API key was rejected")
        if r.status_code >= 400:
            raise ProviderError(f"{self.name} API error {r.status_code}")
        try:
            content = r.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
            # tolerate providers that return args as objects instead of JSON strings
            for o in data.get("operations", []):
                if "args" in o and "args_json" not in o:
                    o["args_json"] = json.dumps(o.pop("args"))
                elif isinstance(o.get("args_json"), dict):
                    o["args_json"] = json.dumps(o["args_json"])
            return PlannerOutput.model_validate(data)
        except (KeyError, IndexError, json.JSONDecodeError, ValidationError) as e:
            raise ProviderError(f"{self.name} returned malformed output") from e


def get_provider() -> BaseProvider | None:
    """Returns the configured LLM provider, or None to use the built-in rule engine."""
    s = get_settings()
    choice = s.ai_provider
    if choice in ("auto", "anthropic") and s.anthropic_api_key:
        return AnthropicProvider(s.anthropic_api_key, s.anthropic_model)
    if choice in ("auto", "openai") and s.openai_api_key:
        return OpenAICompatProvider("openai", s.openai_base_url, s.openai_model, s.openai_api_key)
    if choice in ("auto", "ollama") and s.ollama_base_url:
        return OpenAICompatProvider("ollama", s.ollama_base_url.rstrip("/") + "/v1", s.ollama_model)
    return None


def provider_status() -> dict:
    s = get_settings()
    p = get_provider()
    missing = None
    if p is None:
        if s.ai_provider == "anthropic":
            missing = "ANTHROPIC_API_KEY"
        elif s.ai_provider == "openai":
            missing = "OPENAI_API_KEY"
        elif s.ai_provider == "ollama":
            missing = "OLLAMA_BASE_URL"
    return {
        "configured": s.ai_provider,
        "active": p.name if p else "rules",
        "model": p.model if p else "built-in rule engine",
        "missing": missing,
        "note": None if p else "No LLM key configured — using the built-in deterministic instruction parser. Set ANTHROPIC_API_KEY (or OPENAI_API_KEY / OLLAMA_BASE_URL) on the backend for full natural-language understanding.",
    }
