"""Kakao Talk notifier with OAuth2 token refresh and rate limiting."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import requests

from config.settings import Settings

logger = logging.getLogger(__name__)

KAKAO_SEND_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"

# Limits
DAILY_MESSAGE_LIMIT = 100
COOLDOWN_PER_COIN_S = 60  # 60-second cooldown per coin


class KakaoNotifier:
    """Sends trading alerts via KakaoTalk.

    Features
    --------
    - OAuth2 access token refresh when expired.
    - Daily message limit tracking (100/day).
    - 60-second cooldown per coin to prevent spam.
    - Text template (max 200 chars).

    Parameters
    ----------
    settings : Settings
        Provides Kakao API credentials.
    """

    def __init__(self, settings: Settings) -> None:
        self._rest_api_key = settings.KAKAO_REST_API_KEY
        self._access_token = settings.KAKAO_ACCESS_TOKEN
        self._refresh_token = settings.KAKAO_REFRESH_TOKEN
        self._redirect_uri = settings.KAKAO_REDIRECT_URI
        self._daily_count = 0
        self._daily_reset_time = time.time()
        # coin -> last_send_timestamp
        self._cooldown_tracker: dict[str, float] = {}

    # -- public API -----------------------------------------------------------

    async def send_alert(
        self,
        action: str,
        symbol: str,
        price: float,
        reason: str,
    ) -> bool:
        """Send a trading alert via KakaoTalk.

        Parameters
        ----------
        action : str
            Action type, e.g. ``"매수"``, ``"매도"``, ``"손절"``.
        symbol : str
            Market code, e.g. ``"KRW-BTC"``.
        price : float
            Trade price.
        reason : str
            Brief explanation (truncated to fit 200-char limit).

        Returns
        -------
        bool
            ``True`` if the message was sent successfully.
        """
        # Check daily limit
        self._maybe_reset_daily_count()
        if self._daily_count >= DAILY_MESSAGE_LIMIT:
            logger.warning("Kakao daily limit (%d) reached", DAILY_MESSAGE_LIMIT)
            return False

        # Check cooldown for this coin
        if self._is_on_cooldown(symbol):
            logger.debug("Kakao cooldown active for %s", symbol)
            return False

        # Build message text (max 200 chars)
        text = self._format_message(action, symbol, price, reason)

        # Send
        success = await self._send_message(text)
        if success:
            self._daily_count += 1
            self._cooldown_tracker[symbol] = time.time()
            logger.info("Kakao alert sent: %s %s @ %.0f", action, symbol, price)
        return success

    @property
    def daily_remaining(self) -> int:
        """Number of messages remaining today."""
        self._maybe_reset_daily_count()
        return max(0, DAILY_MESSAGE_LIMIT - self._daily_count)

    # -- message formatting ---------------------------------------------------

    @staticmethod
    def _format_message(
        action: str,
        symbol: str,
        price: float,
        reason: str,
    ) -> str:
        """Build the notification text (max 200 chars).

        Template::

            [ProfitPal] {action} 알림
            종목: {symbol}
            가격: {price}원
            사유: {reason}
        """
        # Format price with commas
        price_str = f"{price:,.0f}"
        base = f"[ProfitPal] {action} 알림\n종목: {symbol}\n가격: {price_str}원\n사유: "
        # Truncate reason to fit within 200 chars total
        max_reason_len = 200 - len(base)
        if max_reason_len <= 0:
            return base[:200]
        truncated_reason = reason[:max_reason_len]
        return base + truncated_reason

    # -- sending --------------------------------------------------------------

    async def _send_message(self, text: str) -> bool:
        """Send a text message via Kakao Talk memo API.

        Uses ``asyncio.to_thread`` since ``requests`` is synchronous.
        """
        try:
            return await asyncio.to_thread(self._send_message_sync, text)
        except Exception:
            logger.exception("Kakao send failed")
            return False

    def _send_message_sync(self, text: str) -> bool:
        """Synchronous message send."""
        template_object = json.dumps(
            {
                "object_type": "text",
                "text": text,
                "link": {"web_url": "https://upbit.com"},
            }
        )
        headers = {"Authorization": f"Bearer {self._access_token}"}
        data = {"template_object": template_object}

        resp = requests.post(KAKAO_SEND_URL, headers=headers, data=data, timeout=10)

        if resp.status_code == 401:
            # Token expired — attempt refresh
            logger.info("Kakao access token expired — refreshing")
            if self._refresh_access_token():
                # Retry with new token
                headers = {"Authorization": f"Bearer {self._access_token}"}
                resp = requests.post(
                    KAKAO_SEND_URL, headers=headers, data=data, timeout=10
                )
            else:
                logger.error("Kakao token refresh failed")
                return False

        if resp.status_code == 200:
            return True
        else:
            logger.error("Kakao send error %d: %s", resp.status_code, resp.text)
            return False

    # -- OAuth2 token refresh -------------------------------------------------

    def _refresh_access_token(self) -> bool:
        """Refresh the Kakao access token using the refresh token.

        Updates ``self._access_token`` (and optionally ``self._refresh_token``)
        on success.
        """
        data = {
            "grant_type": "refresh_token",
            "client_id": self._rest_api_key,
            "refresh_token": self._refresh_token,
        }
        try:
            resp = requests.post(KAKAO_TOKEN_URL, data=data, timeout=10)
            if resp.status_code != 200:
                logger.error(
                    "Kakao token refresh HTTP %d: %s", resp.status_code, resp.text
                )
                return False

            body = resp.json()
            self._access_token = body["access_token"]
            # Kakao may also return a new refresh token
            if "refresh_token" in body:
                self._refresh_token = body["refresh_token"]
            logger.info("Kakao access token refreshed successfully")
            return True
        except Exception:
            logger.exception("Kakao token refresh error")
            return False

    # -- rate limiting helpers ------------------------------------------------

    def _is_on_cooldown(self, symbol: str) -> bool:
        last_sent = self._cooldown_tracker.get(symbol, 0.0)
        return (time.time() - last_sent) < COOLDOWN_PER_COIN_S

    def _maybe_reset_daily_count(self) -> None:
        """Reset the daily counter if 24 hours have elapsed."""
        now = time.time()
        if now - self._daily_reset_time >= 86400:
            self._daily_count = 0
            self._daily_reset_time = now
            logger.info("Kakao daily message counter reset")
