import os
from pathlib import Path

from dotenv import load_dotenv


_PROJECT_DIR = Path(__file__).resolve().parent
load_dotenv(_PROJECT_DIR / ".env", override=True)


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

def parse_sticker_indices(value: str | None) -> list[int] | None:
    """Parse DIALOG_RESET_STICKER_INDICES.

    None or an unset value returns None so the single-index fallback
    remains in effect. An explicitly empty or malformed value raises.
    """

    if value is None:
        return None

    raw = value.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {'"', "'"}:
        raw = raw[1:-1].strip()
    if raw == "":
        raise RuntimeError(
            "DIALOG_RESET_STICKER_INDICES is empty. "
            "Provide a comma-separated list of integers, "
            "for example: 0,1,2,5,10"
        )

    indices: list[int] = []

    for part in raw.split(","):
        token = part.strip()
        if token == "":
            raise RuntimeError(
                "DIALOG_RESET_STICKER_INDICES contains an empty entry. "
                "Use a comma-separated list of integers, "
                "for example: 0,1,2,5,10"
            )
        try:
            index = int(token, 10)
        except ValueError as error:
            raise RuntimeError(
                "DIALOG_RESET_STICKER_INDICES contains a non-integer "
                f"value: {token!r}. Use a comma-separated list of "
                "integers, for example: 0,1,2,5,10"
            ) from error
        if index < 0:
            raise RuntimeError(
                "DIALOG_RESET_STICKER_INDICES contains a negative "
                f"index: {index}. Indices must be >= 0 and match "
                "Telegram sticker-set document order (0 = first sticker)."
            )
        indices.append(index)

    if not indices:
        raise RuntimeError(
            "DIALOG_RESET_STICKER_INDICES is empty. "
            "Provide at least one sticker index."
        )

    return indices


# Sticker pack short name + document index/indices.
DIALOG_RESET_STICKER_SET = get_optional_env(
    "DIALOG_RESET_STICKER_SET"
)

DIALOG_RESET_STICKER_INDEX = get_optional_int(
    "DIALOG_RESET_STICKER_INDEX", 0
)

DIALOG_RESET_STICKER_INDICES = parse_sticker_indices(
    os.getenv("DIALOG_RESET_STICKER_INDICES")
)