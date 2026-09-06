import asyncio
import logging
import random
from datetime import datetime

from telethon.tl.functions.messages import GetStickerSetRequest
from telethon.tl.types import InputStickerSetShortName

from config import (
    DESTINATION_CHAT_ID,
    DIALOG_ABSENT_CONFIRMATIONS,
    DIALOG_MONITOR_INTERVAL,
    DIALOG_MONITOR_TIMEOUT,
    DIALOG_RESET_STICKER_INDEX,
    DIALOG_RESET_STICKER_INDICES,
    DIALOG_RESET_STICKER_SET,
    TARGET_USER_ID,
)
from telegram_client import client


logger = logging.getLogger("telegram_archive")

STATE_UNKNOWN = "unknown"
STATE_PRESENT = "present"
STATE_ABSENT = "absent"


def format_target_label(entity, user_id: int) -> str:
    username = getattr(entity, "username", None)
    if username:
        return f"@{username}"
    return str(user_id)


def is_target_dialog_present(dialogs, target_user_id: int) -> bool:
    for dialog in dialogs:
        if getattr(dialog, "id", None) == target_user_id:
            return True
    return False


def build_dialog_reset_notification(
    *,
    target_label: str,
    conversation_reopened: bool,
    sticker_sent: bool,
    event_time: datetime | None = None,
) -> str:
    stamp = (event_time or datetime.now()).strftime("%H:%M:%S")
    reopened = "✅" if conversation_reopened else "❌"
    sticker = "✅" if sticker_sent else "❌"

    return (
        "⚠️ TEST DIALOG RESET\n"
        "\n"
        f"Target: {target_label}\n"
        "Previous state: Present\n"
        "Current state: Absent\n"
        f"Conversation reopened: {reopened}\n"
        f"Sticker sent: {sticker}\n"
        f"Time: {stamp}"
    )


class DialogResetDetector:
    """Tracks PRESENT → ABSENT for a single target dialog.

    A trigger fires only after a confirmed sequence:
    1. The target dialog was observed as PRESENT (arms the detector).
    2. Then it is observed as ABSENT for `confirmations` consecutive
       successful polls.

    Failed polls (None) never count as absence and never fire.
    After a trigger, the detector stays disarmed until PRESENT is seen
    again, so duplicate absences cannot send multiple stickers.
    """

    def __init__(
        self,
        target_user_id: int,
        confirmations: int = DIALOG_ABSENT_CONFIRMATIONS,
    ):
        self.target_user_id = target_user_id
        self.confirmations = max(1, confirmations)
        self.state = STATE_UNKNOWN
        self.absent_streak = 0
        self.armed = False

    def observe(self, present: bool | None) -> bool:
        """Return True when a confirmed PRESENT → ABSENT should fire."""

        if present is None:
            logger.warning(
                "Target dialog poll failed or was inconclusive; "
                "holding last state (%s). Absence streak reset.",
                self.state,
            )
            self.absent_streak = 0
            return False

        if present:
            if self.state != STATE_PRESENT:
                logger.info(
                    "Target dialog %s is PRESENT.",
                    self.target_user_id,
                )
            self.state = STATE_PRESENT
            self.absent_streak = 0
            self.armed = True
            return False

        if not self.armed:
            logger.info(
                "Target dialog %s is absent, but the detector is "
                "not armed (no confirmed PRESENT yet). Ignoring.",
                self.target_user_id,
            )
            self.state = STATE_ABSENT
            self.absent_streak = 0
            return False

        self.absent_streak += 1
        logger.info(
            "Target dialog %s not found (%s/%s consecutive checks).",
            self.target_user_id,
            self.absent_streak,
            self.confirmations,
        )

        if self.absent_streak < self.confirmations:
            return False

        logger.info(
            "Confirmed PRESENT → ABSENT for target dialog %s.",
            self.target_user_id,
        )
        self.state = STATE_ABSENT
        self.armed = False
        self.absent_streak = 0
        return True


async def _is_target_dialog_present(telegram_client, target_user_id: int) -> bool:
    async for dialog in telegram_client.iter_dialogs():
        if dialog.id == target_user_id:
            return True
    return False


async def poll_target_dialog(
    telegram_client,
    target_user_id: int,
    timeout: int = DIALOG_MONITOR_TIMEOUT,
) -> bool | None:
    try:
        if not telegram_client.is_connected():
            logger.warning(
                "Skipping dialog poll; Telegram client is not connected."
            )
            return None

        return await asyncio.wait_for(
            _is_target_dialog_present(
                telegram_client, target_user_id
            ),
            timeout=timeout,
        )

    except asyncio.CancelledError:
        raise

    except Exception as error:
        logger.warning(
            "Dialog poll failed: %s",
            error,
        )
        return None


def get_configured_sticker_indices() -> list[int]:
    if DIALOG_RESET_STICKER_INDICES:
        return list(DIALOG_RESET_STICKER_INDICES)
    return [DIALOG_RESET_STICKER_INDEX]


def choose_sticker_index(indices: list[int]) -> int:
    if not indices:
        raise RuntimeError(
            "No sticker indices configured. Set "
            "DIALOG_RESET_STICKER_INDICES or DIALOG_RESET_STICKER_INDEX."
        )
    return random.choice(indices)


def validate_sticker_indices(
    indices: list[int],
    pack_size: int,
    set_name: str,
) -> None:
    invalid = [index for index in indices if index < 0 or index >= pack_size]
    if not invalid:
        return

    valid_range = (
        f"0-{pack_size - 1}" if pack_size else "none (pack is empty)"
    )
    raise RuntimeError(
        "Invalid sticker index/indices "
        f"{invalid} for set {set_name!r} "
        f"({pack_size} stickers; valid range is {valid_range}). "
        "Indices use Telegram sticker-set document order "
        "(0 = first sticker), not the visual grid."
    )


async def resolve_reset_sticker(telegram_client):
    if DIALOG_RESET_STICKER_SET:
        indices = get_configured_sticker_indices()
        selected = choose_sticker_index(indices)
        logger.info(
            "Resolving sticker from set %s "
            "(selected index %s from %s).",
            DIALOG_RESET_STICKER_SET,
            selected,
            indices,
        )
        sticker_set = await telegram_client(
            GetStickerSetRequest(
                stickerset=InputStickerSetShortName(
                    short_name=DIALOG_RESET_STICKER_SET
                ),
                hash=0,
            )
        )
        documents = getattr(sticker_set, "documents", None) or []
        if not documents:
            raise RuntimeError(
                f"Sticker set {DIALOG_RESET_STICKER_SET!r} has no documents."
            )
        validate_sticker_indices(
            indices,
            len(documents),
            DIALOG_RESET_STICKER_SET,
        )
        return documents[selected]

    raise RuntimeError(
        "No dialog-reset sticker pack configured. Set "
        "DIALOG_RESET_STICKER_SET."
    )


def sticker_config_summary() -> str:
    if not DIALOG_RESET_STICKER_SET:
        return "not configured"

    if DIALOG_RESET_STICKER_INDICES:
        return (
            f"set {DIALOG_RESET_STICKER_SET!r}, "
            f"indices {list(DIALOG_RESET_STICKER_INDICES)} (random)"
        )

    return (
        f"set {DIALOG_RESET_STICKER_SET!r}, "
        f"index {DIALOG_RESET_STICKER_INDEX}"
    )


async def execute_reset_test(
    telegram_client,
    target_user_id: int = TARGET_USER_ID,
    destination_chat_id: int = DESTINATION_CHAT_ID,
    event_time: datetime | None = None,
) -> str:
    conversation_reopened = False
    sticker_sent = False
    target_label = str(target_user_id)
    entity = None

    logger.info(
        "Executing controlled dialog reset test for %s.",
        target_user_id,
    )

    try:
        logger.info("Resolving target user %s...", target_user_id)
        entity = await telegram_client.get_entity(target_user_id)
        target_label = format_target_label(entity, target_user_id)
        logger.info("Target resolved: %s", target_label)
    except Exception:
        logger.exception(
            "Could not resolve target user %s after dialog disappearance.",
            target_user_id,
        )

    if entity is not None:
        try:
            sticker = await resolve_reset_sticker(telegram_client)
            logger.info(
                "Sending reset sticker to target %s...",
                target_label,
            )
            await telegram_client.send_file(entity, sticker)
            conversation_reopened = True
            sticker_sent = True
            logger.info("Reset sticker sent to target %s.", target_label)
        except Exception:
            logger.exception(
                "Could not send reset sticker to target %s.",
                target_user_id,
            )

    notification = build_dialog_reset_notification(
        target_label=target_label,
        conversation_reopened=conversation_reopened,
        sticker_sent=sticker_sent,
        event_time=event_time,
    )

    try:
        await telegram_client.send_message(
            destination_chat_id,
            notification,
        )
        logger.info(
            "Dialog reset notification sent to destination %s.",
            destination_chat_id,
        )
    except Exception:
        logger.exception(
            "Could not send dialog reset notification to destination."
        )

    return notification


async def dialog_reset_monitor(
    telegram_client=None,
    detector: DialogResetDetector | None = None,
    interval: int = DIALOG_MONITOR_INTERVAL,
    timeout: int = DIALOG_MONITOR_TIMEOUT,
    execute=execute_reset_test,
):
    telegram_client = telegram_client or client
    detector = detector or DialogResetDetector(
        TARGET_USER_ID,
        DIALOG_ABSENT_CONFIRMATIONS,
    )

    logger.info("Dialog reset monitor started.")
    logger.info(
        "Watching target %s every %ss "
        "(%s consecutive absences required). Sticker: %s.",
        detector.target_user_id,
        interval,
        detector.confirmations,
        sticker_config_summary(),
    )

    try:
        while True:
            present = await poll_target_dialog(
                telegram_client,
                detector.target_user_id,
                timeout=timeout,
            )

            if detector.observe(present):
                await execute(telegram_client)

            await asyncio.sleep(interval)

    except asyncio.CancelledError:
        logger.info("Dialog reset monitor stopped.")
        raise
