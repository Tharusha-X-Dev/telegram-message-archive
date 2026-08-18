import asyncio
import logging
import time

from connection_notifications import notify_reconnected
from health_status import set_health_monitor_running, increment_reconnect_count
from telegram_client import client


logger = logging.getLogger("telegram_archive")


CHECK_INTERVAL = 5
CHECK_TIMEOUT = 3


async def heartbeat():
    was_healthy = True
    disconnected_at = None

    logger.info("💓 Health monitor started.")
    set_health_monitor_running(True)

    try:
        while True:
            try:
                await asyncio.wait_for(
                    client.get_me(),
                    timeout=CHECK_TIMEOUT,
                )

                is_healthy = True

            except asyncio.CancelledError:
                raise

            except Exception as error:
                is_healthy = False

                logger.warning(
                    "🔴 Telegram health check failed: %s",
                    error,
                )

            # Connected → Disconnected
            if was_healthy and not is_healthy:
                disconnected_at = time.time()

                logger.warning(
                    "🔴 Telegram connection appears to be unavailable."
                )

            # Disconnected → Connected
            elif not was_healthy and is_healthy:

                if disconnected_at is not None:
                    downtime = time.time() - disconnected_at

                    logger.info(
                        "🟢 Telegram connection restored."
                    )

                    logger.info(
                        "Connection was unavailable for %.1f seconds.",
                        downtime,
                    )

                    await notify_reconnected(downtime)
                    increment_reconnect_count()

                    disconnected_at = None

            was_healthy = is_healthy

            await asyncio.sleep(CHECK_INTERVAL)

    except asyncio.CancelledError:
        set_health_monitor_running(False)
        logger.info("💓 Health monitor stopped.")
        raise