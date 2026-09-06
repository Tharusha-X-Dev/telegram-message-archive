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
    choose_sticker_index,
    execute_reset_test,
    get_configured_sticker_indices,
    is_target_dialog_present,
    poll_target_dialog,
    resolve_reset_sticker,
    sticker_config_summary,
    validate_sticker_indices,
)
from config import parse_sticker_indices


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


class TestParseStickerIndices:
    def test_multiple_indices_parse_correctly(self):
        assert parse_sticker_indices("0,1,2,5,10") == [0, 1, 2, 5, 10]

    def test_whitespace_around_indices(self):
        assert parse_sticker_indices(" 0 , 1,  2 ,5,10 ") == [
            0, 1, 2, 5, 10
        ]

    def test_single_index_string(self):
        assert parse_sticker_indices("0") == [0]

    def test_unset_returns_none(self):
        assert parse_sticker_indices(None) is None

    def test_empty_list_fails_clearly(self):
        with pytest.raises(RuntimeError, match="empty"):
            parse_sticker_indices("")

        with pytest.raises(RuntimeError, match="empty"):
            parse_sticker_indices("   ")

        with pytest.raises(RuntimeError, match="empty entry"):
            parse_sticker_indices(",")

        with pytest.raises(RuntimeError, match="empty entry"):
            parse_sticker_indices("0,,1")

    def test_non_numeric_fails_clearly(self):
        with pytest.raises(RuntimeError, match="non-integer"):
            parse_sticker_indices("0,abc,2")

        with pytest.raises(RuntimeError, match="non-integer"):
            parse_sticker_indices("first")

    def test_negative_index_fails_clearly(self):
        with pytest.raises(RuntimeError, match="negative"):
            parse_sticker_indices("0,-1,2")


class TestChooseStickerIndex:
    def test_single_index_still_works(self):
        assert choose_sticker_index([0]) == 0
        assert choose_sticker_index([5]) == 5

    def test_random_choice_is_mocked(self):
        with patch("dialog_reset.random.choice", return_value=5) as mock_choice:
            selected = choose_sticker_index([0, 1, 2, 5, 10])

        assert selected == 5
        mock_choice.assert_called_once_with([0, 1, 2, 5, 10])

    def test_selection_always_from_configured_indices(self):
        indices = [0, 1, 2, 5, 10]
        seen = {choose_sticker_index(indices) for _ in range(80)}
        assert seen.issubset(set(indices))
        assert len(seen) > 1

    def test_empty_indices_fail_clearly(self):
        with pytest.raises(RuntimeError, match="No sticker indices"):
            choose_sticker_index([])


class TestConfiguredStickerIndices:
    def test_indices_take_precedence_over_single_index(self):
        with patch("dialog_reset.DIALOG_RESET_STICKER_INDICES", [0, 1, 2, 5, 10]):
            with patch("dialog_reset.DIALOG_RESET_STICKER_INDEX", 0):
                assert get_configured_sticker_indices() == [0, 1, 2, 5, 10]

    def test_single_index_fallback_when_indices_unset(self):
        with patch("dialog_reset.DIALOG_RESET_STICKER_INDICES", None):
            with patch("dialog_reset.DIALOG_RESET_STICKER_INDEX", 3):
                assert get_configured_sticker_indices() == [3]


class TestStickerConfigSummary:
    def test_plural_indices_log_format(self):
        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", "gogoli_pack_4"):
            with patch(
                "dialog_reset.DIALOG_RESET_STICKER_INDICES",
                [0, 1, 2, 5, 10],
            ):
                assert sticker_config_summary() == (
                    "set 'gogoli_pack_4', indices [0, 1, 2, 5, 10] (random)"
                )

    def test_single_index_backward_compatible_log(self):
        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", "gogoli_pack_4"):
            with patch("dialog_reset.DIALOG_RESET_STICKER_INDICES", None):
                with patch("dialog_reset.DIALOG_RESET_STICKER_INDEX", 0):
                    assert sticker_config_summary() == (
                        "set 'gogoli_pack_4', index 0"
                    )

    def test_missing_set(self):
        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", None):
            assert sticker_config_summary() == "not configured"


class TestValidateStickerIndices:
    def test_valid_indices_pass(self):
        validate_sticker_indices([0, 1, 2, 5, 10], 12, "gogoli_pack_4")

    def test_out_of_range_fails_clearly(self):
        with pytest.raises(RuntimeError, match="Invalid sticker index"):
            validate_sticker_indices([0, 10], 5, "gogoli_pack_4")


class TestResolveResetSticker:
    @pytest.mark.asyncio
    async def test_single_index_resolves_that_document(self):
        documents = [f"doc-{i}" for i in range(6)]
        mock_client = AsyncMock()
        mock_client.return_value = SimpleNamespace(documents=documents)

        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", "gogoli_pack_4"):
            with patch("dialog_reset.DIALOG_RESET_STICKER_INDICES", None):
                with patch("dialog_reset.DIALOG_RESET_STICKER_INDEX", 0):
                    sticker = await resolve_reset_sticker(mock_client)

        assert sticker == "doc-0"
        mock_client.assert_awaited()

    @pytest.mark.asyncio
    async def test_random_index_resolves_selected_document(self):
        documents = [f"doc-{i}" for i in range(12)]
        mock_client = AsyncMock()
        mock_client.return_value = SimpleNamespace(documents=documents)

        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", "gogoli_pack_4"):
            with patch(
                "dialog_reset.DIALOG_RESET_STICKER_INDICES",
                [0, 1, 2, 5, 10],
            ):
                with patch(
                    "dialog_reset.choose_sticker_index",
                    return_value=5,
                ) as mock_choose:
                    sticker = await resolve_reset_sticker(mock_client)

        mock_choose.assert_called_once_with([0, 1, 2, 5, 10])
        assert sticker == "doc-5"

    @pytest.mark.asyncio
    async def test_out_of_range_index_does_not_silently_fallback(self):
        documents = [f"doc-{i}" for i in range(3)]
        mock_client = AsyncMock()
        mock_client.return_value = SimpleNamespace(documents=documents)

        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", "gogoli_pack_4"):
            with patch(
                "dialog_reset.DIALOG_RESET_STICKER_INDICES",
                [0, 10],
            ):
                with patch(
                    "dialog_reset.choose_sticker_index",
                    return_value=0,
                ):
                    with pytest.raises(RuntimeError, match="Invalid sticker index"):
                        await resolve_reset_sticker(mock_client)

    @pytest.mark.asyncio
    async def test_missing_sticker_set_fails_clearly(self):
        mock_client = AsyncMock()

        with patch("dialog_reset.DIALOG_RESET_STICKER_SET", None):
            with pytest.raises(RuntimeError, match="DIALOG_RESET_STICKER_SET"):
                await resolve_reset_sticker(mock_client)

        mock_client.assert_not_called()


class TestStickerSelectedOnlyOnFire:
    def test_detector_does_not_select_sticker(self):
        detector = DialogResetDetector(TARGET_ID, confirmations=2)

        with patch("dialog_reset.choose_sticker_index") as mock_choose:
            detector.observe(True)
            detector.observe(False)
            fired = detector.observe(False)

        assert fired is True
        mock_choose.assert_not_called()

    @pytest.mark.asyncio
    async def test_one_confirmed_event_sends_exactly_one_sticker(self):
        entity = SimpleNamespace(username="example", id=TARGET_ID)
        mock_client = MagicMock()
        mock_client.get_entity = AsyncMock(return_value=entity)
        mock_client.send_file = AsyncMock()
        mock_client.send_message = AsyncMock()

        with patch(
            "dialog_reset.resolve_reset_sticker",
            new=AsyncMock(return_value="sticker-doc"),
        ) as mock_resolve:
            await execute_reset_test(
                mock_client,
                target_user_id=TARGET_ID,
                destination_chat_id=DESTINATION_ID,
            )

        mock_resolve.assert_awaited_once()
        mock_client.send_file.assert_awaited_once_with(
            entity, "sticker-doc"
        )

    @pytest.mark.asyncio
    async def test_duplicate_absence_does_not_send_multiple_stickers(self):
        from dialog_reset import dialog_reset_monitor

        detector = DialogResetDetector(TARGET_ID, confirmations=2)
        entity = SimpleNamespace(username="example", id=TARGET_ID)
        mock_client = MagicMock()
        mock_client.get_entity = AsyncMock(return_value=entity)
        mock_client.send_file = AsyncMock()
        mock_client.send_message = AsyncMock()

        poll_values = [True, False, False, False, False]
        poll_iter = iter(poll_values)

        async def fake_poll(*args, **kwargs):
            try:
                return next(poll_iter)
            except StopIteration:
                raise asyncio.CancelledError()

        with patch("dialog_reset.poll_target_dialog", side_effect=fake_poll):
            with patch(
                "dialog_reset.resolve_reset_sticker",
                new=AsyncMock(return_value="sticker-doc"),
            ) as mock_resolve:
                with pytest.raises(asyncio.CancelledError):
                    await dialog_reset_monitor(
                        telegram_client=mock_client,
                        detector=detector,
                        interval=0,
                    )

        mock_resolve.assert_awaited_once()
        mock_client.send_file.assert_awaited_once()

