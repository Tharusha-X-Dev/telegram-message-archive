from telethon import TelegramClient

from config import API_ID, API_HASH


client = TelegramClient(
    "telegram_archive",
    API_ID,
    API_HASH,

    # Keep the connection alive and reconnect when possible
    auto_reconnect=True,
    connection_retries=None,
    retry_delay=5,
)