import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import health_status


@pytest.fixture(autouse=True)
def reset_counters():
    """Reset all module-level counters before each test."""
    health_status._start_time = time.monotonic()
    health_status._message_count = 0
    health_status._reconnect_count = 0
    health_status._health_monitor_running = False
    yield
    health_status._health_monitor_running = False


class TestIsHealthCommand:
    def test_health_lowercase(self):
        assert health_status.is_health_command("health") is True

    def test_health_uppercase(self):
        assert health_status.is_health_command("HEALTH") is True

    def test_health_mixed_case(self):
        assert health_status.is_health_command("HeAlTh") is True

    def test_health_with_whitespace(self):
        assert health_status.is_health_command("  health  ") is True

    def test_status(self):
        assert health_status.is_health_command("status") is True

    def test_status_uppercase(self):
        assert health_status.is_health_command("STATUS") is True

    def test_uptime(self):
        assert health_status.is_health_command("uptime") is True

    def test_uptime_uppercase(self):
        assert health_status.is_health_command("UPTIME") is True

    def test_random_text_not_command(self):
        assert health_status.is_health_command("hello") is False

    def test_empty_string(self):
        assert health_status.is_health_command("") is False

    def test_partial_match_not_command(self):
        assert health_status.is_health_command("healthcheck") is False

    def test_command_with_extra_text(self):
        assert health_status.is_health_command("health please") is False


class TestFormatUptime:
    def test_seconds_only(self):
        assert health_status._format_uptime(30) == "30s"

    def test_minutes_and_seconds(self):
        assert health_status._format_uptime(125) == "2m 5s"

    def test_hours_minutes_seconds(self):
        assert health_status._format_uptime(9061) == "2h 31m 1s"

    def test_zero(self):
        assert health_status._format_uptime(0) == "0s"

    def test_exact_hour(self):
        assert health_status._format_uptime(3600) == "1h 0m 0s"


class TestCounters:
    def test_increment_message_count(self):
        assert health_status._message_count == 0
        health_status.increment_message_count()
        assert health_status._message_count == 1
        health_status.increment_message_count()
        assert health_status._message_count == 2

    def test_increment_reconnect_count(self):
        assert health_status._reconnect_count == 0
        health_status.increment_reconnect_count()
        assert health_status._reconnect_count == 1
        health_status.increment_reconnect_count()
        assert health_status._reconnect_count == 2

    def test_set_health_monitor_running(self):
        assert health_status._health_monitor_running is False
        health_status.set_health_monitor_running(True)
        assert health_status._health_monitor_running is True
        health_status.set_health_monitor_running(False)
        assert health_status._health_monitor_running is False


class TestHandleCommand:
    @pytest.mark.asyncio
    @patch("health_status._is_telegram_connected", return_value=True)
    async def test_health_command(self, mock_connected):
        response = await health_status.handle_command("health")
        assert "🟢 HEALTHY" in response
        assert "Telegram: Connected" in response
        assert "Listener: Running" in response
        assert "Health Monitor: Stopped" in response
        assert "Uptime:" in response

    @pytest.mark.asyncio
    @patch("health_status._is_telegram_connected", return_value=False)
    async def test_health_command_disconnected(self, mock_connected):
        response = await health_status.handle_command("health")
        assert "Telegram: Disconnected" in response

    @pytest.mark.asyncio
    @patch("health_status._is_telegram_connected", return_value=True)
    async def test_status_command(self, mock_connected):
        health_status.set_health_monitor_running(True)
        health_status.increment_message_count()
        health_status.increment_message_count()
        health_status.increment_reconnect_count()

        response = await health_status.handle_command("status")
        assert "📊 Telegram Listener Status" in response
        assert "🟢 Service: Running" in response
        assert "🟢 Telegram: Connected" in response
        assert "🟢 Health Monitor: Running" in response
        assert "📨 Messages processed: 2" in response
        assert "🔄 Reconnects: 1" in response

    @pytest.mark.asyncio
    @patch("health_status._is_telegram_connected", return_value=True)
    async def test_uptime_command(self, mock_connected):
        response = await health_status.handle_command("uptime")
        assert "⏱ Uptime:" in response

    @pytest.mark.asyncio
    @patch("health_status._is_telegram_connected", return_value=True)
    async def test_health_monitor_stopped_in_status(self, mock_connected):
        response = await health_status.handle_command("status")
        assert "Health Monitor: Stopped" in response


class TestBuildHealthResponse:
    @patch("health_status._is_telegram_connected", return_value=True)
    def test_all_healthy(self, mock_connected):
        response = health_status._build_health_response()
        assert "🟢 HEALTHY" in response
        assert "Telegram: Connected" in response
        assert "Listener: Running" in response

    @patch("health_status._is_telegram_connected", return_value=False)
    def test_telegram_disconnected(self, mock_connected):
        response = health_status._build_health_response()
        assert "Telegram: Disconnected" in response

    @patch("health_status._is_telegram_connected", return_value=True)
    def test_monitor_running(self, mock_connected):
        health_status.set_health_monitor_running(True)
        response = health_status._build_health_response()
        assert "Health Monitor: Running" in response

    @patch("health_status._is_telegram_connected", return_value=True)
    def test_monitor_stopped(self, mock_connected):
        response = health_status._build_health_response()
        assert "Health Monitor: Stopped" in response


class TestBuildStatusResponse:
    @patch("health_status._is_telegram_connected", return_value=True)
    def test_default_status(self, mock_connected):
        response = health_status._build_status_response()
        assert "📊 Telegram Listener Status" in response
        assert "🟢 Service: Running" in response
        assert "📨 Messages processed: 0" in response
        assert "🔄 Reconnects: 0" in response

    @patch("health_status._is_telegram_connected", return_value=True)
    def test_status_with_counts(self, mock_connected):
        health_status.increment_message_count()
        health_status.increment_message_count()
        health_status.increment_message_count()
        health_status.increment_reconnect_count()

        response = health_status._build_status_response()
        assert "📨 Messages processed: 3" in response
        assert "🔄 Reconnects: 1" in response


class TestMessageHandlerIntegration:
    """Test that message_handler correctly routes commands."""

    @pytest.mark.asyncio
    @patch("message_handler.client")
    @patch("message_handler.is_health_command", return_value=True)
    @patch("message_handler.handle_command", new_callable=AsyncMock)
    @patch("message_handler.DESTINATION_CHAT_ID", 12345)
    @patch("message_handler.TARGET_USER_ID", 99999)
    async def test_destination_health_command(
        self, mock_handle, mock_is_cmd, mock_client
    ):
        mock_handle.return_value = "🟢 HEALTHY"
        mock_client.send_message = AsyncMock()

        sender = MagicMock()
        sender.id = 12345

        event = MagicMock()
        event.get_sender = AsyncMock(return_value=sender)
        event.message.text = "health"
        event.message.media = None

        from message_handler import process_message
        await process_message(event)

        mock_is_cmd.assert_called_once_with("health")
        mock_handle.assert_called_once_with("health")
        mock_client.send_message.assert_called_once_with(
            12345, "🟢 HEALTHY"
        )

    @pytest.mark.asyncio
    @patch("message_handler.client")
    @patch("message_handler.is_health_command", return_value=False)
    @patch("message_handler.DESTINATION_CHAT_ID", 12345)
    @patch("message_handler.TARGET_USER_ID", 99999)
    @patch("message_handler.increment_message_count")
    async def test_destination_non_command_ignored(
        self, mock_inc, mock_is_cmd, mock_client
    ):
        sender = MagicMock()
        sender.id = 12345

        event = MagicMock()
        event.get_sender = AsyncMock(return_value=sender)
        event.message.text = "hello"
        event.message.media = None

        from message_handler import process_message
        await process_message(event)

        mock_is_cmd.assert_called_once_with("hello")
        mock_client.send_message.assert_not_called()

    @pytest.mark.asyncio
    @patch("message_handler.client")
    @patch("message_handler.is_health_command", return_value=True)
    @patch("message_handler.handle_command", new_callable=AsyncMock)
    @patch("message_handler.DESTINATION_CHAT_ID", 12345)
    @patch("message_handler.TARGET_USER_ID", 99999)
    async def test_unauthorized_sender_ignored(
        self, mock_handle, mock_is_cmd, mock_client
    ):
        sender = MagicMock()
        sender.id = 11111

        event = MagicMock()
        event.get_sender = AsyncMock(return_value=sender)
        event.message.text = "health"
        event.message.media = None

        from message_handler import process_message
        await process_message(event)

        mock_is_cmd.assert_not_called()
        mock_handle.assert_not_called()
        mock_client.send_message.assert_not_called()

    @pytest.mark.asyncio
    @patch("message_handler.client")
    @patch("message_handler.is_health_command", return_value=True)
    @patch("message_handler.handle_command", new_callable=AsyncMock)
    @patch("message_handler.DESTINATION_CHAT_ID", 12345)
    @patch("message_handler.TARGET_USER_ID", 99999)
    @patch("message_handler.increment_message_count")
    async def test_target_user_message_still_forwarded(
        self, mock_inc, mock_handle, mock_is_cmd, mock_client
    ):
        mock_client.send_message = AsyncMock()

        sender = MagicMock()
        sender.id = 99999
        sender.first_name = "TestUser"

        event = MagicMock()
        event.get_sender = AsyncMock(return_value=sender)
        event.message.text = "hello world"
        event.message.media = None

        from message_handler import process_message
        await process_message(event)

        mock_is_cmd.assert_not_called()
        mock_handle.assert_not_called()
        mock_client.send_message.assert_called_once_with(
            12345,
            "📩 Message from TestUser:\n\nhello world"
        )
        mock_inc.assert_called_once()
