"""Abstract base class for all AI agents in the trading committee."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod

from google import genai
from google.genai import types

from config.settings import Settings
from persistence.models import AgentDecision, TradingContext

logger = logging.getLogger(__name__)

_AGENT_TIMEOUT_SECONDS = 60
_MAX_RETRIES = 3


class BaseAgent(ABC):
    """Base class providing Gemini client init, timeout, and error handling.

    Subclasses must set ``system_prompt`` and implement ``analyze()``.
    """

    system_prompt: str = ""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._client: genai.Client | None = None
        self._model = self._settings.GEMINI_MODEL

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def analyze(self, context: TradingContext) -> AgentDecision:
        """Analyze market data and return a trading decision."""

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    async def _call_gemini(
        self,
        contents: str,
        response_schema: type = AgentDecision,
    ) -> str:
        """Call Gemini with structured JSON output, with 429 backoff retry.

        Retries up to _MAX_RETRIES times on rate-limit (429) errors,
        using the server-suggested retry delay when available.
        """
        config = types.GenerateContentConfig(
            system_instruction=self.system_prompt,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        client = self._get_client()

        for attempt in range(_MAX_RETRIES):
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=self._model,
                        contents=contents,
                        config=config,
                    ),
                    timeout=_AGENT_TIMEOUT_SECONDS,
                )
                return response.text or ""
            except Exception as exc:
                exc_str = str(exc)
                if "429" not in exc_str and "RESOURCE_EXHAUSTED" not in exc_str:
                    raise  # non-retryable error

                if attempt == _MAX_RETRIES - 1:
                    raise  # exhausted retries

                # Parse retry delay from error or use exponential backoff
                wait = self._parse_retry_delay(exc_str, default=15.0 * (attempt + 1))
                logger.warning(
                    "[%s] 429 rate-limited — retrying in %.0fs (attempt %d/%d)",
                    self.__class__.__name__, wait, attempt + 1, _MAX_RETRIES,
                )
                await asyncio.sleep(wait)

        # unreachable, but keeps type checker happy
        raise RuntimeError("Exhausted retries")

    @staticmethod
    def _parse_retry_delay(error_text: str, default: float = 15.0) -> float:
        """Extract retryDelay seconds from Gemini 429 error message."""
        import re
        match = re.search(r'retryDelay["\']?:\s*["\']?(\d+(?:\.\d+)?)', error_text)
        if match:
            return min(float(match.group(1)) + 1.0, 120.0)  # cap at 2min
        return default

    @staticmethod
    def _fallback_decision(reason: str) -> AgentDecision:
        """Return a safe hold decision when Gemini call fails."""
        logger.warning("Fallback decision triggered: %s", reason)
        return AgentDecision(
            action="hold",
            confidence=0.0,
            reasoning=f"분석 실패: {reason}",
            key_indicators=[],
        )

    def _get_client(self) -> genai.Client:
        """Lazy-init Gemini client — defers API key validation to first call."""
        if self._client is None:
            api_key = self._settings.GEMINI_API_KEY
            if not api_key:
                raise RuntimeError(
                    "GEMINI_API_KEY is not set. Add it to .env file."
                )
            self._client = genai.Client(api_key=api_key)
        return self._client
