import logging

from config import DESTINATION_CHAT_ID
from telegram_client import client


logger = logging.getLogger("telegram_archive")


async def notify_shutdown():

    try:

        if not client.is_connected():
            logger.info(
                "Telegram is already disconnected. "
                "Skipping shutdown notification."
            )
            return

        await client.send_message(
            DESTINATION_CHAT_ID,
            "🔴 Telegram listener stopped.\n\n"
            "The application was shut down cleanly."
        )

        logger.info(
            "Shutdown notification sent."
        )

    except Exception:

        logger.exception(
            "Could not send shutdown notification."
        )


async def graceful_shutdown():

    logger.info("===================================")
    logger.info("Graceful shutdown started.")
    logger.info("===================================")

    try:

        await notify_shutdown()

    finally:

        if client.is_connected():

            logger.info(
                "Disconnecting from Telegram..."
            )

            await client.disconnect()

            logger.info(
                "🟢 Telegram client disconnected."
            )

        else:

            logger.info(
                "Telegram client already disconnected."
            )

    logger.info(
        "Application shutdown complete."
    )