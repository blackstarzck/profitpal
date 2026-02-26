"""CryptoPanic news fetcher with sentiment summarisation."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from config.settings import Settings

logger = logging.getLogger(__name__)

CRYPTOPANIC_BASE = "https://cryptopanic.com/api/v1/posts/"
POLL_INTERVAL_S = 60  # 1-minute polling


class NewsFetcher:
    """Polls CryptoPanic for hot crypto news and produces a sentiment summary.

    Parameters
    ----------
    settings : Settings
        Provides ``CRYPTOPANIC_AUTH_TOKEN``.
    on_news : async callback, optional
        ``async def handler(summary: str) -> None`` invoked when new news is
        processed.  The *summary* string is suitable for
        ``TradingContext.news_summary``.
    """

    def __init__(
        self,
        settings: Settings,
        on_news: Any | None = None,
    ) -> None:
        self._auth_token = settings.CRYPTOPANIC_AUTH_TOKEN
        self._on_news = on_news
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._client: httpx.AsyncClient | None = None
        self._last_summary: str = ""

    # -- public ---------------------------------------------------------------

    @property
    def last_summary(self) -> str:
        """Most recently computed news sentiment summary."""
        return self._last_summary

    async def start(self) -> None:
        """Start the polling loop."""
        if self._running:
            return
        if not self._auth_token or self._auth_token.startswith("your_"):
            logger.warning("NewsFetcher 비활성 — CRYPTOPANIC_AUTH_TOKEN 미설정")
            return
        self._running = True
        self._client = httpx.AsyncClient(timeout=30.0)
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("NewsFetcher started (interval=%ds)", POLL_INTERVAL_S)

    async def stop(self) -> None:
        """Stop polling and release resources."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        logger.info("NewsFetcher stopped")

    async def fetch_news(self, currency: str = "BTC") -> list[dict[str, Any]]:
        """Fetch hot news for a specific currency.

        Returns a list of article dicts with ``title`` and ``votes``.
        """
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30.0)

        params: dict[str, str] = {
            "auth_token": self._auth_token,
            "currencies": currency,
            "filter": "hot",
        }

        try:
            resp = await self._client.get(CRYPTOPANIC_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()
            results: list[dict[str, Any]] = data.get("results", [])
            return results
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403, 404):
                logger.warning(
                    "CryptoPanic %d — API 토큰 무효 또는 엔드포인트 불가. NewsFetcher 비활성화",
                    exc.response.status_code,
                )
                self._running = False
                return []
            logger.error("CryptoPanic HTTP %d: %s", exc.response.status_code, exc)
            return []
        except httpx.RequestError as exc:
            logger.error("CryptoPanic request error: %s", exc)
            return []

    def summarise_sentiment(self, articles: list[dict[str, Any]]) -> str:
        """Build a human-readable sentiment summary from CryptoPanic articles.

        Aggregates bullish/bearish/positive/negative vote counts and returns a
        compact string suitable for ``TradingContext.news_summary``.
        """
        if not articles:
            return "뉴스 없음"

        total_bullish = 0
        total_bearish = 0
        total_positive = 0
        total_negative = 0
        titles: list[str] = []

        for article in articles:
            votes = article.get("votes", {})
            total_bullish += votes.get("bullish", 0)
            total_bearish += votes.get("bearish", 0)
            total_positive += votes.get("positive", 0)
            total_negative += votes.get("negative", 0)
            title = article.get("title", "")
            if title:
                titles.append(title)

        # Determine overall sentiment
        bull_score = total_bullish + total_positive
        bear_score = total_bearish + total_negative
        total_votes = bull_score + bear_score

        if total_votes == 0:
            sentiment = "중립"
            ratio = 0.0
        elif bull_score > bear_score:
            ratio = bull_score / total_votes
            if ratio > 0.75:
                sentiment = "매우 긍정"
            else:
                sentiment = "긍정"
        elif bear_score > bull_score:
            ratio = bear_score / total_votes
            if ratio > 0.75:
                sentiment = "매우 부정"
            else:
                sentiment = "부정"
        else:
            sentiment = "중립"
            ratio = 0.5

        # Build summary
        headline = titles[0][:60] if titles else "없음"
        summary = (
            f"감성: {sentiment} (긍정 {bull_score}/부정 {bear_score}) | "
            f"기사 {len(articles)}건 | 헤드라인: {headline}"
        )
        return summary

    # -- internals ------------------------------------------------------------

    async def _poll_loop(self) -> None:
        """Background polling loop."""
        while self._running:
            try:
                articles = await self.fetch_news()
                self._last_summary = self.summarise_sentiment(articles)
                logger.debug("NewsFetcher summary: %s", self._last_summary)
                if self._on_news is not None:
                    await self._on_news(self._last_summary)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("NewsFetcher poll error")

            try:
                await asyncio.sleep(POLL_INTERVAL_S)
            except asyncio.CancelledError:
                break
