import asyncio

from dialog_reset import dialog_reset_monitor
from health import heartbeat
from logger import setup_logger
from message_handler import register_handlers
from startup_check import run_startup_checks
from shutdown import graceful_shutdown
from telegram_client import client


logger = setup_logger()

register_handlers()


async def run_application():

    logger.info("===================================")
    logger.info("Telegram Message Listener")
    logger.info("===================================")
    logger.info("Status: Starting")
    logger.info("Automatic reconnection: Enabled")
    logger.info("Health monitoring: Enabled")
    logger.info("Dialog reset monitoring: Enabled")
    logger.info("===================================")

    heartbeat_task = None
    dialog_monitor_task = None

    try:
        # --------------------------------
        # Connect
        # --------------------------------
        logger.info("Connecting to Telegram...")

        await client.start()

        logger.info("🟢 Connected to Telegram")

        # --------------------------------
        # Startup checks
        # --------------------------------
        await run_startup_checks()

        # --------------------------------
        # Start health monitor
        # --------------------------------
        heartbeat_task = asyncio.create_task(
            heartbeat()
        )

        dialog_monitor_task = asyncio.create_task(
            dialog_reset_monitor()
        )

        logger.info(
            "📨 Message listener started."
        )

        logger.info(
            "Waiting for messages..."
        )

        # --------------------------------
        # Run Telegram listener
        # --------------------------------
        await client.run_until_disconnected()

    except asyncio.CancelledError:

        logger.info(
            "Application task cancelled."
        )

        raise

    except KeyboardInterrupt:

        logger.info(
            "Keyboard interrupt received."
        )

    except Exception:

        logger.exception(
            "Unexpected application error."
        )

    finally:

        # --------------------------------
        # Stop heartbeat cleanly
        # --------------------------------
        if heartbeat_task is not None:

            logger.info(
                "Stopping health monitor..."
            )

            heartbeat_task.cancel()

            try:
                await heartbeat_task

            except asyncio.CancelledError:
                pass

        if dialog_monitor_task is not None:

            logger.info(
                "Stopping dialog reset monitor..."
            )

            dialog_monitor_task.cancel()

            try:
                await dialog_monitor_task

            except asyncio.CancelledError:
                pass

        # --------------------------------
        # Graceful shutdown
        # --------------------------------
        await graceful_shutdown()


async def main():

    await run_application()


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Application stopped by user."
        )

    except Exception:

        logger.exception(
            "Fatal application error."
        )