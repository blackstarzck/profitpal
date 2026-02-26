"""ProfitPal — AI committee-based crypto trading bot.

Entry point: initializes all subsystems and runs the async event loop.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from typing import Any

import uvicorn

from config import get_settings
from persistence import Database
from data.upbit_rest import UpbitRest
from data.upbit_stream import UpbitStream
from data.news_fetcher import NewsFetcher
from data.whale_tracker import WhaleTracker
from data.coin_selector import CoinSelector
from committee.blackboard import Blackboard
from committee.orchestrator import CommitteeOrchestrator
from execution.executor import OrderExecutor
from execution.risk_manager import RiskManager
from notification.kakao_notifier import KakaoNotifier
from notification.telegram_notifier import TelegramNotifier
from dashboard.app import create_app

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(open(sys.stdout.fileno(), mode='w', encoding='utf-8', closefd=False))],
)
logger = logging.getLogger(__name__)


async def _run_uvicorn(app: Any, host: str = "0.0.0.0", port: int = 8000) -> None:
    """Run uvicorn in-process without blocking the event loop."""
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


async def _committee_loop(
    orchestrator: CommitteeOrchestrator,
    coin_selector: CoinSelector,
    executor: OrderExecutor,
    kakao: KakaoNotifier,
    telegram: TelegramNotifier,
    shutdown_event: asyncio.Event,
) -> None:
    """Periodic committee analysis loop."""
    settings = orchestrator._settings
    interval = settings.CANDLE_INTERVAL * 60  # minutes → seconds
    SHORT_RETRY = 30  # seconds — retry quickly when blackboard has no data yet

    # Give ticker stream time to populate the blackboard before first run
    logger.info("Committee loop: waiting 30s for initial ticker data...")
    try:
        await asyncio.sleep(SHORT_RETRY)
    except asyncio.CancelledError:
        return

    while not shutdown_event.is_set():
        ran_any = False
        try:
            symbols = coin_selector.selected_coins
            if not symbols:
                await asyncio.sleep(10)
                continue

            decisions = await orchestrator.process_queue(symbols)
            ran_any = len(decisions) > 0

            for decision in decisions:
                if decision.final_action == "hold":
                    continue

                # Execute trade
                symbol = decision.reasoning.split()[0] if decision.reasoning else ""
                # Get symbol from blackboard contexts
                for sym in symbols:
                    ctx = await orchestrator.blackboard.get_context(sym)
                    if ctx is None:
                        continue
                    # Match by checking the most recently processed
                    session_result = None
                    if decision.final_action == "buy":
                        session_result = await executor.buy(
                            symbol=sym,
                            price=ctx.current_price,
                            session_id=f"committee-{sym}",
                            reason=decision.reasoning[:100],
                        )
                    elif decision.final_action == "sell":
                        session_result = await executor.sell(
                            symbol=sym,
                            price=ctx.current_price,
                            session_id=f"committee-{sym}",
                            reason=decision.reasoning[:100],
                        )

                    if session_result is not None:
                        # Notify
                        action_kr = "매수" if decision.final_action == "buy" else "매도"
                        sent = await kakao.send_alert(
                            action=action_kr,
                            symbol=sym,
                            price=ctx.current_price,
                            reason=decision.reasoning[:80],
                        )
                        if not sent:
                            await telegram.send_alert(
                                action=action_kr,
                                symbol=sym,
                                price=ctx.current_price,
                                reason=decision.reasoning[:80],
                            )
                    break  # one decision per committee run

        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("Committee loop error")

        # Use shorter retry if no committee sessions ran (cold-start / no data)
        sleep_time = interval if ran_any else SHORT_RETRY
        logger.info("Committee loop: next run in %ds", sleep_time)
        try:
            await asyncio.sleep(sleep_time)
        except asyncio.CancelledError:
            break


async def main() -> None:
    """Application entry point."""
    settings = get_settings()
    logger.info("환경 로드 완료 (%s 모드)", settings.TRADING_MODE)

    shutdown_event = asyncio.Event()

    def _signal_handler() -> None:
        logger.info("종료 신호 수신 — 정상 종료 중...")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    if sys.platform != "win32":
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _signal_handler)

    async with Database() as db:
        logger.info("SQLite DB 연결 (WAL 모드)")

        # --- Shared state ---
        blackboard = Blackboard()
        upbit_rest = UpbitRest(settings)

        # --- Phase 1: Data collectors ---
        coin_selector = CoinSelector(settings, upbit_rest, db)
        news_fetcher = NewsFetcher(settings)
        whale_tracker = WhaleTracker(settings)

        # Initial coin selection before starting stream
        selected = await coin_selector.select_coins()
        logger.info("초기 코인 선택: %s", selected)

        async def _on_ticker(data: dict[str, Any]) -> None:
            """Callback for UpbitStream — update blackboard."""
            symbol = data.get("cd", "")  # SIMPLE format: 'cd' = code
            price = float(data.get("tp", 0))  # 'tp' = trade price
            change_rate = float(data.get("scr", 0))  # 'scr' = signed change rate
            volume = float(data.get("atp24h", 0))  # 'atp24h' = acc trade price 24h
            if symbol and price > 0:
                await blackboard.update_context(
                    symbol,
                    current_price=price,
                    change_rate_1h=change_rate,
                    volume_24h=volume,
                    ohlcv_5m=[],
                    rsi=50.0,
                    ema_short=price,
                    ema_long=price,
                    atr_14=0.0,
                )

            # Broadcast to dashboard — transform Upbit SIMPLE format to frontend schema
            app_state = getattr(dashboard_app, "state", None)
            if app_state and hasattr(app_state, "ws_manager") and symbol and price > 0:
                ticker_payload = {
                    "symbol": symbol,
                    "price": price,
                    "change24h": round(change_rate * 100, 2),
                    "volume": volume,
                    "signal": "hold",
                }
                await app_state.ws_manager.broadcast("ticker", ticker_payload)

        upbit_stream = UpbitStream(selected, _on_ticker)

        # --- Phase 2: Committee orchestrator ---
        orchestrator = CommitteeOrchestrator(
            settings=settings,
            database=db,
            blackboard=blackboard,
        )

        # --- Phase 3: Execution ---
        executor = OrderExecutor(settings, upbit_rest, db)
        risk_manager = RiskManager(settings, upbit_rest, executor, db)

        # --- Phase 4: Notifications ---
        kakao = KakaoNotifier(settings)
        telegram = TelegramNotifier(settings)

        # --- Phase 5: Dashboard ---
        dashboard_app = create_app(db, blackboard)
        orchestrator._ws_manager = dashboard_app.state.ws_manager

        # --- Start all subsystems ---
        logger.info("서브시스템 시작 중...")
        await upbit_stream.start()
        await coin_selector.start()
        await news_fetcher.start()
        await whale_tracker.start()
        await risk_manager.start()

        # Run dashboard and committee loop as background tasks
        dashboard_task = asyncio.create_task(
            _run_uvicorn(dashboard_app, port=8000)
        )
        committee_task = asyncio.create_task(
            _committee_loop(
                orchestrator, coin_selector, executor,
                kakao, telegram, shutdown_event,
            )
        )

        logger.info(
            "ProfitPal 가동 완료 — %d개 코인 감시 중 (%d분 주기)",
            len(selected),
            settings.CANDLE_INTERVAL,
        )

        try:
            await shutdown_event.wait()
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass

        # --- Graceful shutdown ---
        logger.info("서브시스템 종료 중...")
        committee_task.cancel()
        dashboard_task.cancel()

        await risk_manager.stop()
        await whale_tracker.stop()
        await news_fetcher.stop()
        await coin_selector.stop()
        await upbit_stream.stop()

        # Wait for tasks to finish
        for task in (committee_task, dashboard_task):
            try:
                await task
            except asyncio.CancelledError:
                pass

    logger.info("ProfitPal 종료 완료")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
