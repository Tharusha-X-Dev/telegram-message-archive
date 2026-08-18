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