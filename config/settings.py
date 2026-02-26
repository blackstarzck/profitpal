"""Configuration management using pydantic-settings."""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file.

    All fields map 1:1 to the .env.example template.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    # --- Upbit API ---
    UPBIT_ACCESS_KEY: str = ""
    UPBIT_SECRET_KEY: str = ""

    # --- Google Gemini API ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"

    # --- CryptoPanic API ---
    CRYPTOPANIC_AUTH_TOKEN: str = ""

    # --- CryptoQuant API ---
    CRYPTOQUANT_API_KEY: str = ""

    # --- Kakao API ---
    KAKAO_REST_API_KEY: str = ""
    KAKAO_REDIRECT_URI: str = "http://localhost:8000/kakao/callback"
    KAKAO_ACCESS_TOKEN: str = ""
    KAKAO_REFRESH_TOKEN: str = ""

    # --- Telegram API ---
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # --- System Settings ---
    TRADING_MODE: Literal["paper", "live"] = "paper"
    INITIAL_CAPITAL: int = 1_000_000
    MAX_POSITION_PCT: float = 0.2
    COIN_COUNT: int = 5
    COIN_REFRESH_INTERVAL: int = 3600
    ATR_PERIOD: int = 14
    CANDLE_INTERVAL: int = 5
