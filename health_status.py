import logging
import time

from telegram_client import client


logger = logging.getLogger("telegram_archive")


_start_time = time.monotonic()
_message_count = 0
_reconnect_count = 0
_health_monitor_running = False


def set_health_monitor_running(running: bool):
    global _health_monitor_running
    _health_monitor_running = running


def increment_message_count():
    global _message_count
    _message_count += 1


def increment_reconnect_count():
    global _reconnect_count
    _reconnect_count += 1


def _format_uptime(seconds: float) -> str:
    total = int(seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60

    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    elif minutes > 0:
        return f"{minutes}m {secs}s"
    else:
        return f"{secs}s"


def _get_uptime() -> str:
    elapsed = time.monotonic() - _start_time
    return _format_uptime(elapsed)


def _is_telegram_connected() -> bool:
    try:
        return client.is_connected()
    except Exception:
        return False


COMMANDS = {"health", "status", "uptime"}


def is_health_command(text: str) -> bool:
    return text.strip().lower() in COMMANDS


async def handle_command(text: str) -> str:
    command = text.strip().lower()

    logger.info(
        "Health command received from destination"
    )

    if command == "uptime":
        response = f"⏱ Uptime: {_get_uptime()}"
    elif command == "status":
        response = _build_status_response()
    else:
        response = _build_health_response()

    logger.info("Health response sent successfully")
    return response


def _build_health_response() -> str:
    telegram_status = (
        "Connected" if _is_telegram_connected()
        else "Disconnected"
    )
    monitor_status = (
        "Running" if _health_monitor_running
        else "Stopped"
    )

    return (
        f"🟢 HEALTHY\n"
        f"Telegram: {telegram_status}\n"
        f"Listener: Running\n"
        f"Health Monitor: {monitor_status}\n"
        f"Uptime: {_get_uptime()}"
    )


def _build_status_response() -> str:
    telegram_status = (
        "Connected" if _is_telegram_connected()
        else "Disconnected"
    )
    monitor_status = (
        "Running" if _health_monitor_running
        else "Stopped"
    )

    return (
        f"📊 Telegram Listener Status\n"
        f"\n"
        f"🟢 Service: Running\n"
        f"🟢 Telegram: {telegram_status}\n"
        f"🟢 Health Monitor: {monitor_status}\n"
        f"⏱ Uptime: {_get_uptime()}\n"
        f"📨 Messages processed: {_message_count}\n"
        f"🔄 Reconnects: {_reconnect_count}"
    )
