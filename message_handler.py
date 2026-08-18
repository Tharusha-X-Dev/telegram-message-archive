import logging

from telethon import events
from telethon.errors import FileReferenceExpiredError

from config import TARGET_USER_ID, DESTINATION_CHAT_ID
from health_status import handle_command, is_health_command, increment_message_count
from telegram_client import client


logger = logging.getLogger("telegram_archive")


async def process_message(event):
    sender = await event.get_sender()
    message = event.message

    # --------------------------------
    # Health/status commands from destination
    # --------------------------------
    if (
        sender.id == DESTINATION_CHAT_ID
        and message.text
        and is_health_command(message.text)
    ):
        response = await handle_command(message.text)
        await client.send_message(
            DESTINATION_CHAT_ID, response
        )
        return

    # Ignore everyone except the configured target
    if sender.id != TARGET_USER_ID:
        return

    sender_name = getattr(sender, "first_name", "Unknown")

    logger.info("===================================")
    logger.info("New message from target")
    logger.info("Sender: %s", sender_name)

    # -------------------------
    # Text
    # -------------------------
    if message.text and not message.media:
        logger.info("Type: Text")
        logger.info("Message received")

        await client.send_message(
            DESTINATION_CHAT_ID,
            f"📩 Message from {sender_name}:\n\n{message.text}"
        )

        logger.info("Text sent successfully.")

    # -------------------------
    # Photo
    # -------------------------
    elif message.photo:
        logger.info("Type: Photo")

        caption = (
            f"📷 Photo from {sender_name}"
            + (f"\n\n{message.text}" if message.text else "")
        )

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=caption
        )

        logger.info("Photo sent successfully.")

    # -------------------------
    # Video
    # -------------------------
    elif message.video:
        logger.info("Type: Video")

        caption = (
            f"🎥 Video from {sender_name}"
            + (f"\n\n{message.text}" if message.text else "")
        )

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=caption
        )

        logger.info("Video sent successfully.")

    # -------------------------
    # Sticker
    # -------------------------
    elif message.sticker:
        logger.info("Type: Sticker")

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media
        )

        logger.info("Sticker sent successfully.")

    # -------------------------
    # Voice
    # -------------------------
    elif message.voice:
        logger.info("Type: Voice Message")

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=f"🎙️ Voice message from {sender_name}"
        )

        logger.info("Voice message sent successfully.")

    # -------------------------
    # Audio
    # -------------------------
    elif message.audio:
        logger.info("Type: Audio")

        caption = (
            f"🎵 Audio from {sender_name}"
            + (f"\n\n{message.text}" if message.text else "")
        )

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=caption
        )

        logger.info("Audio sent successfully.")

    # -------------------------
    # GIF
    # -------------------------
    elif message.gif:
        logger.info("Type: GIF")

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=f"🎞️ GIF from {sender_name}"
        )

        logger.info("GIF sent successfully.")

    # -------------------------
    # Document
    # -------------------------
    elif message.document:
        logger.info("Type: Document / File")

        file_name = "Unknown file"

        if message.file:
            file_name = message.file.name or "Unnamed file"

        logger.info("File: %s", file_name)

        await client.send_file(
            DESTINATION_CHAT_ID,
            message.media,
            caption=(
                f"📄 File from {sender_name}\n"
                f"Name: {file_name}"
            )
        )

        logger.info("Document sent successfully.")

    # -------------------------
    # Other media
    # -------------------------
    elif message.media:
        media_type = type(message.media).__name__

        logger.info("Type: Other Media")
        logger.info("Media: %s", media_type)

        await client.send_message(
            DESTINATION_CHAT_ID,
            f"📎 New media from {sender_name}\n"
            f"Type: {media_type}"
        )

        logger.info("Media notification sent.")

    else:
        logger.info("Type: Unknown")

    increment_message_count()
    logger.info("===================================")


def register_handlers():

    @client.on(events.NewMessage(incoming=True))
    async def message_handler(event):

        try:
            await process_message(event)

        except FileReferenceExpiredError:
            logger.warning(
                "Media could not be resent because Telegram "
                "marked the media reference as unavailable."
            )

        except Exception:
            logger.exception("Error processing message")