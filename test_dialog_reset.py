import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from dialog_reset import (
    DialogResetDetector,
    STATE_ABSENT,
    STATE_PRESENT,
    STATE_UNKNOWN,
    build_dialog_reset_notification,
    execute_reset_test,
    is_target_dialog_present,
    poll_target_dialog,
)


TARGET_ID = 11111
OTHER_ID = 22222
DESTINATION_ID = 33333


def _dialog(dialog_id):
    return SimpleNamespace(id=dialog_id)


class TestIsTargetDialogPresent:
    def test_target_present(self):
        dialogs = [_dialog(OTHER_ID), _dialog(TARGET_ID)]
        assert is_target_dialog_present(dialogs, TARGET_ID) is True

    def test_unrelated_dialogs_do_not_match(self):
        dialogs = [_dialog(OTHER_ID), _dialog(44444)]
        assert is_target_dialog_present(dialogs, TARGET_ID) is False

    def test_empty_dialog_list(self):
        assert is_target_dialog_present([], TARGET_ID) is False


class TestDialogResetDetector:
    def test_present_to_absent_requires_confirmation(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)

        assert detector.observe(True) is False
        assert detector.state == STATE_PRESENT
        assert detector.armed is True

        assert detector.observe(False) is False
        assert detector.observe(False) is True
        assert detector.state == STATE_ABSENT
        assert detector.armed is False

    def test_single_absence_does_not_trigger(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        detector.observe(True)

        assert detector.observe(False) is False
        assert detector.state == STATE_PRESENT

    def test_temporary_api_failure_does_not_trigger(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        detector.observe(True)

        assert detector.observe(None) is False
        assert detector.observe(False) is False
        assert detector.observe(None) is False
        assert detector.observe(False) is False
        assert detector.state == STATE_PRESENT
        assert detector.armed is True

    def test_api_failure_resets_absence_streak(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        detector.observe(True)
        detector.observe(False)

        assert detector.absent_streak == 1
        assert detector.observe(None) is False
        assert detector.absent_streak == 0

        assert detector.observe(False) is False
        assert detector.observe(False) is True

    def test_duplicate_absence_does_not_retrigger(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        detector.observe(True)
        assert detector.observe(False) is False
        assert detector.observe(False) is True

        assert detector.observe(False) is False
        assert detector.observe(False) is False
        assert detector.observe(False) is False

    def test_present_again_allows_future_trigger(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        detector.observe(True)
        detector.observe(False)
        assert detector.observe(False) is True

        detector.observe(True)
        assert detector.armed is True
        assert detector.state == STATE_PRESENT

        assert detector.observe(False) is False
        assert detector.observe(False) is True

    def test_absent_before_present_does_not_trigger(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)

        assert detector.state == STATE_UNKNOWN
        assert detector.observe(False) is False
        assert detector.observe(False) is False
        assert detector.observe(False) is False
        assert detector.armed is False

    def test_unrelated_present_dialogs_do_not_arm_detector(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        unrelated_present = is_target_dialog_present(
            [_dialog(OTHER_ID)], TARGET_ID
        )

        assert unrelated_present is False
        assert detector.observe(unrelated_present) is False
        assert detector.armed is False
        assert detector.observe(False) is False


class TestBuildDialogResetNotification:
    def test_success_notification(self):
        text = build_dialog_reset_notification(
            target_label="@example",
            conversation_reopened=True,
            sticker_sent=True,
            event_time=datetime(2026, 9, 6, 20, 15, 32),
        )

        assert text == (
            "⚠️ TEST DIALOG RESET\n"
            "\n"
            "Target: @example\n"
            "Previous state: Present\n"
            "Current state: Absent\n"
            "Conversation reopened: ✅\n"
            "Sticker sent: ✅\n"
            "Time: 20:15:32"
        )

    def test_failure_notification(self):
        text = build_dialog_reset_notification(
            target_label="11111",
            conversation_reopened=False,
            sticker_sent=False,
            event_time=datetime(2026, 9, 6, 8, 0, 0),
        )

        assert "Conversation reopened: ❌" in text
        assert "Sticker sent: ❌" in text
        assert "Target: 11111" in text


class TestPollTargetDialog:
    @pytest.mark.asyncio
    async def test_disconnected_is_inconclusive(self):
        mock_client = MagicMock()
        mock_client.is_connected.return_value = False

        result = await poll_target_dialog(mock_client, TARGET_ID)

        assert result is None

    @pytest.mark.asyncio
    async def test_api_error_is_inconclusive(self):
        async def failing_iter():
            raise RuntimeError("FLOOD")
            yield  # pragma: no cover

        mock_client = MagicMock()
        mock_client.is_connected.return_value = True
        mock_client.iter_dialogs.return_value = failing_iter()

        result = await poll_target_dialog(mock_client, TARGET_ID)

        assert result is None

    @pytest.mark.asyncio
    async def test_finds_target_and_ignores_others(self):
        async def dialogs():
            yield _dialog(OTHER_ID)
            yield _dialog(TARGET_ID)
            yield _dialog(55555)

        mock_client = MagicMock()
        mock_client.is_connected.return_value = True
        mock_client.iter_dialogs.return_value = dialogs()

        result = await poll_target_dialog(mock_client, TARGET_ID)

        assert result is True

    @pytest.mark.asyncio
    async def test_missing_target_is_absent(self):
        async def dialogs():
            yield _dialog(OTHER_ID)

        mock_client = MagicMock()
        mock_client.is_connected.return_value = True
        mock_client.iter_dialogs.return_value = dialogs()

        result = await poll_target_dialog(mock_client, TARGET_ID)

        assert result is False


class TestExecuteResetTest:
    @pytest.mark.asyncio
    async def test_notification_sent_to_destination(self):
        entity = SimpleNamespace(username="example", id=TARGET_ID)
        mock_client = MagicMock()
        mock_client.get_entity = AsyncMock(return_value=entity)
        mock_client.send_file = AsyncMock()
        mock_client.send_message = AsyncMock()

        with patch(
            "dialog_reset.resolve_reset_sticker",
            new=AsyncMock(return_value="sticker-doc"),
        ):
            notification = await execute_reset_test(
                mock_client,
                target_user_id=TARGET_ID,
                destination_chat_id=DESTINATION_ID,
                event_time=datetime(2026, 9, 6, 20, 15, 32),
            )

        mock_client.get_entity.assert_awaited_once_with(TARGET_ID)
        mock_client.send_file.assert_awaited_once_with(
            entity, "sticker-doc"
        )
        mock_client.send_message.assert_awaited_once_with(
            DESTINATION_ID,
            notification,
        )
        assert "Target: @example" in notification
        assert "Conversation reopened: ✅" in notification
        assert "Sticker sent: ✅" in notification

    @pytest.mark.asyncio
    async def test_does_not_send_sticker_to_unrelated_user(self):
        entity = SimpleNamespace(username="example", id=TARGET_ID)
        mock_client = MagicMock()
        mock_client.get_entity = AsyncMock(return_value=entity)
        mock_client.send_file = AsyncMock()
        mock_client.send_message = AsyncMock()

        with patch(
            "dialog_reset.resolve_reset_sticker",
            new=AsyncMock(return_value="sticker-doc"),
        ):
            await execute_reset_test(
                mock_client,
                target_user_id=TARGET_ID,
                destination_chat_id=DESTINATION_ID,
            )

        sent_to = mock_client.send_file.await_args.args[0]
        assert sent_to is entity
        assert getattr(sent_to, "id", None) != OTHER_ID


class TestForwardingStillWorks:
    @pytest.mark.asyncio
    @patch("message_handler.client")
    @patch("message_handler.DESTINATION_CHAT_ID", DESTINATION_ID)
    @patch("message_handler.TARGET_USER_ID", TARGET_ID)
    @patch("message_handler.increment_message_count")
    async def test_target_text_still_forwarded(
        self, mock_inc, mock_client
    ):
        mock_client.send_message = AsyncMock()

        sender = MagicMock()
        sender.id = TARGET_ID
        sender.first_name = "AccountA"

        event = MagicMock()
        event.get_sender = AsyncMock(return_value=sender)
        event.message.text = "hello from A"
        event.message.media = None

        from message_handler import process_message
        await process_message(event)

        mock_client.send_message.assert_called_once_with(
            DESTINATION_ID,
            "📩 Message from AccountA:\n\nhello from A",
        )
        mock_inc.assert_called_once()


class TestMonitorDoesNotDoubleFire:
    @pytest.mark.asyncio
    async def test_execute_called_once_until_present_again(self):
        from dialog_reset import dialog_reset_monitor

        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        execute = AsyncMock()
        poll_values = [
            True,
            False,
            False,
            False,
            False,
            True,
            False,
            False,
        ]
        poll_iter = iter(poll_values)

        async def fake_poll(*args, **kwargs):
            try:
                return next(poll_iter)
            except StopIteration:
                raise asyncio.CancelledError()

        with patch(
            "dialog_reset.poll_target_dialog",
            side_effect=fake_poll,
        ):
            with pytest.raises(asyncio.CancelledError):
                await dialog_reset_monitor(
                    telegram_client=MagicMock(),
                    detector=detector,
                    interval=0,
                    execute=execute,
                )

        assert execute.await_count == 2
