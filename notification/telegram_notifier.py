"""Telegram notifier — backup channel when Kakao is unavailable."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import telebot  # pyTelegramBotAPI

from config.settings import Settings

logger = logging.getLogger(__name__)

# Rate limits per Telegram Bot API
GLOBAL_RATE_LIMIT = 30  # messages per second (global)
PER_CHAT_RATE_LIMIT_S = 1.0  # 1 msg/s per chat


class TelegramNotifier:
    """Sends trading alerts via Telegram as a backup notification channel.

    Uses pyTelegramBotAPI (synchronous) wrapped with ``asyncio.to_thread()``.

    Parameters
    ----------
    settings : Settings
        Provides ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID``.
    """

    def __init__(self, settings: Settings) -> None:
        self._token = settings.TELEGRAM_BOT_TOKEN
        self._chat_id = settings.TELEGRAM_CHAT_ID
        self._bot: telebot.TeleBot | None = None
        # Per-chat rate limiting
        self._last_send_time: float = 0.0
        # Global rate limiting: track timestamps in the last second
        self._global_timestamps: list[float] = []

    # -- lazy init ------------------------------------------------------------

    def _get_bot(self) -> telebot.TeleBot:
        if self._bot is None:
            self._bot = telebot.TeleBot(self._token)
        return self._bot

    # -- public API -----------------------------------------------------------

    async def send_alert(
        self,
        action: str,
        symbol: str,
        price: float,
        reason: str,
    ) -> bool:
        """Send a trading alert via Telegram.

        Parameters
        ----------
        action : str
            Action type, e.g. ``"매수"``, ``"매도"``.
        symbol : str
            Market code.
        price : float
            Trade price.
        reason : str
            Brief explanation.

        Returns
        -------
        bool
            ``True`` if the message was sent successfully.
        """
        text = self._format_message(action, symbol, price, reason)
        return await self.send_message(text)

    async def send_message(self, text: str) -> bool:
        """Send a raw text message to the configured chat.

        Handles per-chat and global rate limiting.
        """
        # Enforce per-chat rate limit (1 msg/s)
        await self._enforce_per_chat_limit()

        # Enforce global rate limit (30 msg/s)
        await self._enforce_global_limit()

        try:
            result = await asyncio.to_thread(self._send_sync, text)
            return result
        except Exception:
            logger.exception("Telegram send failed")
            return False

    # -- formatting -----------------------------------------------------------

    @staticmethod
    def _format_message(
        action: str,
        symbol: str,
        price: float,
        reason: str,
    ) -> str:
        """Build a simple text notification."""
        price_str = f"{price:,.0f}"
        return (
            f"[ProfitPal] {action} 알림\n"
            f"종목: {symbol}\n"
            f"가격: {price_str}원\n"
            f"사유: {reason}"
        )

    # -- synchronous send (runs in thread) ------------------------------------

    def _send_sync(self, text: str) -> bool:
        """Blocking send via pyTelegramBotAPI."""
        bot = self._get_bot()
        try:
            bot.send_message(chat_id=self._chat_id, text=text)
            self._last_send_time = time.time()
            self._global_timestamps.append(time.time())
            logger.info("Telegram message sent to chat %s", self._chat_id)
            return True
        except Exception as exc:
            logger.error("Telegram send error: %s", exc)
            return False

    # -- rate limiting --------------------------------------------------------

    async def _enforce_per_chat_limit(self) -> None:
        """Wait if necessary to maintain 1 msg/s per chat."""
        elapsed = time.time() - self._last_send_time
        if elapsed < PER_CHAT_RATE_LIMIT_S:
            wait = PER_CHAT_RATE_LIMIT_S - elapsed
            logger.debug("Telegram per-chat rate limit — waiting %.2fs", wait)
            await asyncio.sleep(wait)

    async def _enforce_global_limit(self) -> None:
        """Wait if necessary to stay within 30 msg/s globally."""
        now = time.time()
        # Prune timestamps older than 1 second
        self._global_timestamps = [
            ts for ts in self._global_timestamps if now - ts < 1.0
        ]
        if len(self._global_timestamps) >= GLOBAL_RATE_LIMIT:
            oldest = self._global_timestamps[0]
            wait = 1.0 - (now - oldest)
            if wait > 0:
                logger.debug("Telegram global rate limit — waiting %.2fs", wait)
                await asyncio.sleep(wait)
