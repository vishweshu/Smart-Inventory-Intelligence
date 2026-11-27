from abc import ABC, abstractmethod
import json
from typing import Any, Dict, List
import httpx
from app.core.config import get_settings

settings = get_settings()

SYSTEM_GUARDRAIL = (
    "You are STOCKPILOT COPILOT, an enterprise supply-chain intelligence assistant. "
    "STRICT RULE: Never invent inventory quantities, customer orders, supplier names, dates, or INR amounts. "
    "Only cite numbers and entities present in the provided TOOL_CONTEXT JSON. "
    "If data is insufficient, explicitly state what is missing. "
    "You have READ and RECOMMEND permissions only; you can NEVER create purchase orders or send supplier emails."
)


class LLMProvider(ABC):
    provider_name: str = "abstract"

    @abstractmethod
    def synthesize_copilot_response(self, question: str, tool_context: Dict[str, Any]) -> str:
        pass


class DeterministicGroundedProvider(LLMProvider):
    """Zero-dependency local provider that synthesizes responses purely from verified backend tool records."""

    provider_name = "deterministic_grounded"

    def synthesize_copilot_response(self, question: str, tool_context: Dict[str, Any]) -> str:
        # The orchestrator passes pre-structured factual summary in tool_context["grounded_summary"]
        return tool_context.get("grounded_summary", "Analysis complete based on live database records.")


class OllamaProvider(LLMProvider):
    """Local Ollama LLM provider via /api/chat with automatic grounded fallback if Ollama is offline."""

    provider_name = "ollama"

    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def synthesize_copilot_response(self, question: str, tool_context: Dict[str, Any]) -> str:
        prompt = (
            f"User Question: {question}\n\n"
            f"TOOL_CONTEXT (authoritative database facts):\n{json.dumps(tool_context, default=str)}\n\n"
            "Provide a concise, executive, strictly grounded answer citing exact order numbers, SKUs, dates, and INR values from TOOL_CONTEXT."
        )
        try:
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": SYSTEM_GUARDRAIL},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = data.get("message", {}).get("content", "").strip()
                if text:
                    return text
        except Exception:
            pass
        return tool_context.get("grounded_summary", "Local Ollama unavailable; returning deterministic database analysis.")


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible API provider (OpenAI, vLLM, Groq, LM Studio) with safe fallback."""

    provider_name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def synthesize_copilot_response(self, question: str, tool_context: Dict[str, Any]) -> str:
        if not self.api_key:
            return tool_context.get("grounded_summary", "")
        prompt = (
            f"User Question: {question}\n\n"
            f"TOOL_CONTEXT (authoritative database facts):\n{json.dumps(tool_context, default=str)}\n\n"
            "Answer strictly using TOOL_CONTEXT."
        )
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "temperature": 0.1,
                        "messages": [
                            {"role": "system", "content": SYSTEM_GUARDRAIL},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                choices: List[Dict[str, Any]] = data.get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        return text
        except Exception:
            pass
        return tool_context.get("grounded_summary", "")


def get_llm_provider() -> LLMProvider:
    mode = settings.LLM_PROVIDER.lower()
    if mode == "ollama":
        return OllamaProvider(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
    if mode == "openai" and settings.OPENAI_API_KEY:
        return OpenAICompatibleProvider(settings.OPENAI_API_BASE, settings.OPENAI_API_KEY, settings.OPENAI_MODEL)
    return DeterministicGroundedProvider()
