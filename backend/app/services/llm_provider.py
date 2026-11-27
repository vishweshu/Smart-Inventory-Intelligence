import json
from typing import Any, Dict, Optional
from app.core.config import get_settings
from app.core.logging import logger


def _looks_like_real_key(key: str) -> bool:
    if not key:
        return False
    lower = key.strip().lower()
    if len(lower) < 16:
        return False
    if lower.startswith("sk-12345") or "replace" in lower or "dummy" in lower or "example" in lower:
        return False
    return True


class LLMProviderAbstraction:
    """Configurable AI provider abstraction supporting Gemini, OpenAI, and explicit Local Deterministic mode.
    API keys are only read server-side from environment variables and never exposed to the frontend.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._disabled_providers: set[str] = set()

    def _has_gemini(self) -> bool:
        return "gemini" not in self._disabled_providers and _looks_like_real_key(self.settings.GEMINI_API_KEY)

    def _has_openai(self) -> bool:
        return "openai" not in self._disabled_providers and _looks_like_real_key(self.settings.OPENAI_API_KEY)

    def active_provider_name(self) -> str:
        pref = self.settings.AI_PROVIDER.lower()
        if pref in ("auto", "gemini") and self._has_gemini():
            return f"gemini ({self.settings.GEMINI_MODEL})"
        if pref in ("auto", "openai") and self._has_openai():
            return f"openai ({self.settings.OPENAI_MODEL})"
        return "Deterministic Grounded Engine"

    def is_llm_configured(self) -> bool:
        pref = self.settings.AI_PROVIDER.lower()
        if pref == "local":
            return False
        return self._has_gemini() or self._has_openai()

    def generate_json(self, system_prompt: str, user_prompt: str) -> Optional[Dict[str, Any]]:
        if not self.is_llm_configured():
            return None

        pref = self.settings.AI_PROVIDER.lower()
        if pref in ("auto", "gemini") and self._has_gemini():
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.settings.GEMINI_API_KEY)
                response = client.models.generate_content(
                    model=self.settings.GEMINI_MODEL,
                    contents=f"{system_prompt}\n\nUser input:\n{user_prompt}",
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                    ),
                )
                return json.loads(response.text)
            except Exception as exc:
                logger.warning("Gemini JSON generation failed, falling back to local analyzer: %s", exc)
                if "401" in str(exc) or "API_KEY_INVALID" in str(exc):
                    self._disabled_providers.add("gemini")

        if pref in ("auto", "openai") and self._has_openai():
            try:
                from openai import OpenAI

                client = OpenAI(api_key=self.settings.OPENAI_API_KEY)
                resp = client.chat.completions.create(
                    model=self.settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                )
                content = resp.choices[0].message.content or "{}"
                return json.loads(content)
            except Exception as exc:
                logger.warning("OpenAI JSON generation failed, falling back to local analyzer: %s", exc)
                if "401" in str(exc) or "invalid_api_key" in str(exc):
                    self._disabled_providers.add("openai")
        return None

    def synthesize_narrative(self, system_prompt: str, structured_facts: Dict[str, Any], user_question: str) -> Optional[str]:
        if not self.is_llm_configured():
            return None

        prompt = (
            f"{system_prompt}\n\n"
            f"GROUNDED DATABASE FACTS (use ONLY these exact numbers; do not invent any values):\n"
            f"{json.dumps(structured_facts, indent=2, default=str)}\n\n"
            f"USER QUESTION: {user_question}"
        )
        pref = self.settings.AI_PROVIDER.lower()
        if pref in ("auto", "gemini") and self._has_gemini():
            try:
                from google import genai

                client = genai.Client(api_key=self.settings.GEMINI_API_KEY)
                resp = client.models.generate_content(model=self.settings.GEMINI_MODEL, contents=prompt)
                return resp.text
            except Exception as exc:
                logger.warning("Gemini narrative synthesis failed: %s", exc)

        if pref in ("auto", "openai") and self._has_openai():
            try:
                from openai import OpenAI

                client = OpenAI(api_key=self.settings.OPENAI_API_KEY)
                resp = client.chat.completions.create(
                    model=self.settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.2,
                )
                return resp.choices[0].message.content
            except Exception as exc:
                logger.warning("OpenAI narrative synthesis failed: %s", exc)
        return None


llm_provider = LLMProviderAbstraction()
