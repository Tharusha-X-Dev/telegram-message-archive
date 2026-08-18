import logging

from config import TARGET_USER_ID, DESTINATION_CHAT_ID
from telegram_client import client


logger = logging.getLogger("telegram_archive")


async def run_startup_checks():
    logger.info("Running startup checks...")

    # --------------------------------
    # Check authenticated account
    # --------------------------------
    me = await client.get_me()

    if me is None:
        raise RuntimeError(
            "Could not retrieve the authenticated Telegram account."
        )

    logger.info(
        "✅ Account check passed: %s",
        me.first_name
    )

    # --------------------------------
    # Check target user
    # --------------------------------
    try:
        target = await client.get_entity(
            TARGET_USER_ID
        )

        logger.info(
            "✅ Target user check passed: %s",
            getattr(target, "first_name", "Unknown")
        )

    except Exception as error:
        raise RuntimeError(
            f"Could not resolve target user "
            f"{TARGET_USER_ID}: {error}"
        ) from error

    # --------------------------------
    # Check destination chat
    # --------------------------------
    try:
        destination = await client.get_entity(
            DESTINATION_CHAT_ID
        )

        logger.info(
            "✅ Destination check passed: %s",
            getattr(destination, "first_name", None)
            or getattr(destination, "title", None)
            or "Unknown"
        )

    except Exception as error:
        raise RuntimeError(
            f"Could not resolve destination chat "
            f"{DESTINATION_CHAT_ID}: {error}"
        ) from error

    # --------------------------------
    # Check sending permission
    # --------------------------------
    try:
        await client.send_message(
            DESTINATION_CHAT_ID,
            "🟢 Startup self-test passed.\n\n"
            "Telegram listener is ready."
        )

        logger.info(
            "✅ Destination send test passed."
        )

    except Exception as error:
        raise RuntimeError(
            "Could not send test message to "
            f"destination chat: {error}"
        ) from error

    logger.info(
        "==================================="
    )
    logger.info(
        "✅ All startup checks passed."
    )
    logger.info(
        "==================================="
    )