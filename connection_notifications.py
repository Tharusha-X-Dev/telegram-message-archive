import logging

from config import DESTINATION_CHAT_ID
from telegram_client import client


logger = logging.getLogger("telegram_archive")


async def send_connection_notification(message):
    try:
        await client.send_message(
            DESTINATION_CHAT_ID,
            message
        )

        logger.info(
            "Connection notification sent."
        )

    except Exception:
        logger.exception(
            "Could not send connection notification."
        )


async def notify_connected():
    await send_connection_notification(
        "🟢 Telegram listener connected.\n\n"
        "The connection is active and the listener is running."
    )


async def notify_reconnected(downtime_seconds=None):

    if downtime_seconds is not None:
        minutes = int(downtime_seconds // 60)
        seconds = int(downtime_seconds % 60)

        downtime = f"{minutes}m {seconds}s"

        message = (
            "🟢 Telegram listener reconnected.\n\n"
            f"Connection was unavailable for approximately {downtime}."
        )

    else:
        message = (
            "🟢 Telegram listener reconnected.\n\n"
            "The connection is active again."
        )

    await send_connection_notification(message)