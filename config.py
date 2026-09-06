import os

from dotenv import load_dotenv


load_dotenv()


def get_required_env(name: str) -> str:

    value = os.getenv(name)

    if not value:
        raise RuntimeError(
            f"Missing required environment variable: {name}"
        )

    return value


API_ID = int(
    get_required_env("TELEGRAM_API_ID")
)

API_HASH = get_required_env(
    "TELEGRAM_API_HASH"
)

TARGET_USER_ID = int(
    get_required_env("TARGET_USER_ID")
)

DESTINATION_CHAT_ID = int(
    get_required_env("DESTINATION_CHAT_ID")
)


def get_optional_env(name: str, default: str | None = None) -> str | None:

    value = os.getenv(name)

    if value is None or value.strip() == "":
        return default

    return value.strip()


def get_optional_int(name: str, default: int) -> int:

    value = get_optional_env(name)

    if value is None:
        return default

    return int(value)


# Dialog reset test monitor (Account A delete-for-both → Account B action)
DIALOG_MONITOR_INTERVAL = get_optional_int(
    "DIALOG_MONITOR_INTERVAL", 60
)

DIALOG_MONITOR_TIMEOUT = get_optional_int(
    "DIALOG_MONITOR_TIMEOUT", 15
)

DIALOG_ABSENT_CONFIRMATIONS = get_optional_int(
    "DIALOG_ABSENT_CONFIRMATIONS", 2
)

# Preferred: sticker pack short name + document index.
# Fallback: local file path (may upload as a document, not a sticker).
DIALOG_RESET_STICKER_SET = get_optional_env(
    "DIALOG_RESET_STICKER_SET"
)

DIALOG_RESET_STICKER_INDEX = get_optional_int(
    "DIALOG_RESET_STICKER_INDEX", 0
)

DIALOG_RESET_STICKER_FILE = get_optional_env(
    "DIALOG_RESET_STICKER_FILE"
)