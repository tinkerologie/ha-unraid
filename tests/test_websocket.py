"""Tests for the UnraidWebSocketManager."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from unraid_api.exceptions import (
    UnraidAuthenticationError,
    UnraidConnectionError,
)
from unraid_api.models import DockerContainerStats

from custom_components.unraid.const import (
    WS_INITIAL_RETRY_DELAY,
    WS_RETRY_BACKOFF_FACTOR,
)
from custom_components.unraid.websocket import (
    ContainerStatsSnapshot,
    UnraidWebSocketManager,
)

# =============================================================================
# Helpers
# =============================================================================


def _make_manager(
    *,
    api_client: AsyncMock | None = None,
    system_coordinator: MagicMock | None = None,
    storage_coordinator: MagicMock | None = None,
) -> UnraidWebSocketManager:
    """Create a WebSocket manager with mocked dependencies."""
    if api_client is None:
        api_client = AsyncMock()
    if system_coordinator is None:
        system_coordinator = MagicMock()
        system_coordinator.data = MagicMock()
    return UnraidWebSocketManager(
        api_client=api_client,
        system_coordinator=system_coordinator,
        server_name="TestServer",
        storage_coordinator=storage_coordinator,
    )


def _make_container_stats(
    container_id: str = "abc123",
    cpu_percent: float = 25.5,
    mem_usage: str = "512MiB / 16GiB",
    mem_percent: float = 3.1,
) -> DockerContainerStats:
    """Create a mock DockerContainerStats."""
    stats = MagicMock(spec=DockerContainerStats)
    stats.id = container_id
    stats.cpuPercent = cpu_percent
    stats.memUsage = mem_usage
    stats.memPercent = mem_percent
    stats.blockIO = "10MB / 5MB"
    stats.netIO = "1GB / 500MB"
    return stats


# =============================================================================
# ContainerStatsSnapshot Tests
# =============================================================================


class TestContainerStatsSnapshot:
    """Tests for ContainerStatsSnapshot dataclass."""

    def test_default_empty(self) -> None:
        """Test that a new snapshot starts with empty stats."""
        snapshot = ContainerStatsSnapshot()
        assert snapshot.stats == {}

    def test_stores_stats(self) -> None:
        """Test that stats can be stored and retrieved."""
        snapshot = ContainerStatsSnapshot()
        stats = _make_container_stats("container1")
        snapshot.stats["container1"] = stats
        assert snapshot.stats["container1"] is stats

    def test_multiple_containers(self) -> None:
        """Test storing stats for multiple containers."""
        snapshot = ContainerStatsSnapshot()
        stats1 = _make_container_stats("c1", cpu_percent=10.0)
        stats2 = _make_container_stats("c2", cpu_percent=20.0)
        snapshot.stats["c1"] = stats1
        snapshot.stats["c2"] = stats2
        assert len(snapshot.stats) == 2
        assert snapshot.stats["c1"].cpuPercent == 10.0
        assert snapshot.stats["c2"].cpuPercent == 20.0


# =============================================================================
# UnraidWebSocketManager — Lifecycle Tests
# =============================================================================


class TestWebSocketManagerLifecycle:
    """Tests for start/stop lifecycle."""

    @pytest.mark.asyncio
    async def test_start_creates_tasks(self) -> None:
        """Test that async_start creates background tasks."""
        manager = _make_manager()
        # Make subscriptions wait forever so tasks stay alive
        api = manager._api_client
        api.subscribe_container_stats = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_ups_updates = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_notification_added = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_array_updates = AsyncMock(side_effect=asyncio.CancelledError)

        await manager.async_start()
        assert manager._running is True
        assert len(manager._tasks) == 4
        # Clean up
        await manager.async_stop()

    @pytest.mark.asyncio
    async def test_start_skips_ups_subscription_when_disabled(self) -> None:
        """No ups_updates subscription starts when UPS monitoring is off."""

        async def wait_forever() -> Any:
            await asyncio.Event().wait()
            yield  # pragma: no cover

        api = AsyncMock()
        api.subscribe_container_stats = wait_forever
        api.subscribe_notification_added = wait_forever
        api.subscribe_array_updates = wait_forever
        api.subscribe_ups_updates = MagicMock()
        system_coordinator = MagicMock()
        system_coordinator.data = MagicMock()
        manager = UnraidWebSocketManager(
            api_client=api,
            system_coordinator=system_coordinator,
            server_name="TestServer",
            enable_ups_updates=False,
        )

        await manager.async_start()
        await asyncio.sleep(0)
        assert len(manager._tasks) == 3
        assert all("ups_updates" not in task.get_name() for task in manager._tasks)
        api.subscribe_ups_updates.assert_not_called()
        await manager.async_stop()

    @pytest.mark.asyncio
    async def test_start_idempotent(self) -> None:
        """Test that calling start twice doesn't duplicate tasks."""
        manager = _make_manager()
        api = manager._api_client
        api.subscribe_container_stats = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_ups_updates = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_notification_added = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_array_updates = AsyncMock(side_effect=asyncio.CancelledError)

        await manager.async_start()
        await manager.async_start()  # Second call should be no-op
        assert len(manager._tasks) == 4
        await manager.async_stop()

    @pytest.mark.asyncio
    async def test_stop_cancels_tasks(self) -> None:
        """Test that async_stop cancels all tasks and clears state."""
        manager = _make_manager()
        api = manager._api_client
        api.subscribe_container_stats = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_ups_updates = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_notification_added = AsyncMock(side_effect=asyncio.CancelledError)

        await manager.async_start()
        # Add some container stats to verify they get cleared
        manager.container_stats.stats["test"] = _make_container_stats()
        await manager.async_stop()

        assert manager._running is False
        assert len(manager._tasks) == 0
        assert len(manager.container_stats.stats) == 0

    @pytest.mark.asyncio
    async def test_stop_idempotent(self) -> None:
        """Test that calling stop when not running is safe."""
        manager = _make_manager()
        await manager.async_stop()  # Should not raise
        assert manager._running is False


# =============================================================================
# UnraidWebSocketManager — Container Stats Subscription Tests
# =============================================================================


class TestContainerStatsSubscription:
    """Tests for container stats WebSocket subscription."""

    @pytest.mark.asyncio
    async def test_container_stats_stored(self) -> None:
        """Test that container stats are stored in the snapshot."""
        stats1 = _make_container_stats("c1", cpu_percent=15.0)
        stats2 = _make_container_stats("c2", cpu_percent=30.0)

        async def mock_subscribe() -> Any:
            yield stats1
            yield stats2

        system_coordinator = MagicMock()
        system_coordinator.data = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_container_stats()

        assert "c1" in manager.container_stats.stats
        assert "c2" in manager.container_stats.stats
        assert manager.container_stats.stats["c1"].cpuPercent == 15.0

    @pytest.mark.asyncio
    async def test_container_stats_no_coordinator_push(self) -> None:
        """Test that container stats are stored without pushing to coordinator."""
        stats = _make_container_stats("c1")

        async def mock_subscribe() -> Any:
            yield stats

        system_coordinator = MagicMock()
        system_coordinator.data = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_container_stats()

        assert "c1" in manager.container_stats.stats
        system_coordinator.async_set_updated_data.assert_not_called()

    @pytest.mark.asyncio
    async def test_container_stats_sanitizes_ansi_escape_codes(self) -> None:
        """
        ANSI control sequences are stripped from the container ID key.

        The subscription streams raw `docker stats` terminal output; the
        first row of each sample cycle arrives with clear-screen/cursor-home
        escapes glued onto the ID, which would otherwise corrupt the dict
        key for that container permanently (output order is stable).
        """
        dirty = _make_container_stats(
            "server-uuid:\x1b[J\x1b[H25d9c2630a90", cpu_percent=12.5
        )

        async def mock_subscribe() -> Any:
            yield dirty

        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(api_client=api_client)
        manager._running = True
        await manager._handle_container_stats()

        assert "server-uuid:25d9c2630a90" in manager.container_stats.stats
        assert (
            manager.container_stats.stats["server-uuid:25d9c2630a90"].cpuPercent == 12.5
        )

    @pytest.mark.asyncio
    async def test_container_stats_skips_none_id(self) -> None:
        """Test that stats with None id are skipped."""
        stats = _make_container_stats()
        stats.id = None

        async def mock_subscribe() -> Any:
            yield stats

        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(api_client=api_client)
        manager._running = True
        await manager._handle_container_stats()

        assert len(manager.container_stats.stats) == 0

    @pytest.mark.asyncio
    async def test_container_stats_stored_when_coordinator_data_none(self) -> None:
        """Test that stats are stored even when coordinator data is None."""
        stats = _make_container_stats("c1")

        async def mock_subscribe() -> Any:
            yield stats

        system_coordinator = MagicMock()
        system_coordinator.data = None
        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_container_stats()

        assert "c1" in manager.container_stats.stats


# =============================================================================
# UnraidWebSocketManager — UPS Updates Subscription Tests
# =============================================================================


class TestUpsUpdatesSubscription:
    """Tests for UPS updates WebSocket subscription."""

    @pytest.mark.asyncio
    async def test_ups_update_triggers_refresh(self) -> None:
        """Test that UPS updates trigger system coordinator refresh."""
        update = MagicMock()

        async def mock_subscribe() -> Any:
            yield update

        system_coordinator = AsyncMock()

        system_coordinator.request_ups_query = MagicMock()
        system_coordinator.data = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_ups_updates()

        system_coordinator.async_request_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_ups_update_ends_ups_query_backoff(self) -> None:
        """Each UPS event asks the coordinator to query UPS devices again."""

        async def mock_subscribe() -> Any:
            yield {"id": "ups-1", "status": "ONLINE"}
            yield {"id": "ups-1", "status": "ONBATT"}

        system_coordinator = AsyncMock()
        system_coordinator.request_ups_query = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_ups_updates()

        # Also on a debounced event, so the next poll includes the UPS query.
        assert system_coordinator.request_ups_query.call_count == 2

    @pytest.mark.asyncio
    async def test_empty_ups_update_keeps_ups_query_backoff(self) -> None:
        """Empty or error UPS events do not end the UPS query backoff."""

        async def mock_subscribe() -> Any:
            yield {}
            yield None

        system_coordinator = AsyncMock()
        system_coordinator.request_ups_query = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True
        await manager._handle_ups_updates()

        system_coordinator.request_ups_query.assert_not_called()


# =============================================================================
# UnraidWebSocketManager — Array Updates Subscription Tests
# =============================================================================


def _make_array_update(state: str | None) -> MagicMock:
    """Create a mock ArraySubscriptionUpdate."""
    update = MagicMock()
    update.state = state
    return update


class TestArrayUpdatesSubscription:
    """Tests for array updates WebSocket subscription."""

    @staticmethod
    def _manager_with_array_events(
        events: list[MagicMock],
    ) -> tuple[UnraidWebSocketManager, AsyncMock]:
        """Create a running manager whose array subscription yields events."""

        async def mock_subscribe() -> Any:
            for event in events:
                yield event

        storage_coordinator = AsyncMock()
        api_client = AsyncMock()
        api_client.subscribe_array_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            storage_coordinator=storage_coordinator,
        )
        manager._running = True
        return manager, storage_coordinator

    @pytest.mark.asyncio
    async def test_heartbeats_do_not_trigger_refresh(self) -> None:
        """
        state=None heartbeats (sent ~every 30s) must never refresh storage.

        Refreshing on heartbeats polled storage every 30 seconds and woke
        spun-down disks — the regression that got this subscription removed
        in v2026.4.1 (#211, #206).
        """
        manager, storage_coordinator = self._manager_with_array_events(
            [_make_array_update(None) for _ in range(5)],
        )
        await manager._handle_array_updates()

        storage_coordinator.async_request_refresh.assert_not_called()

    @pytest.mark.asyncio
    async def test_state_change_triggers_refresh(self) -> None:
        """An actual array state change triggers a storage refresh (#247)."""
        manager, storage_coordinator = self._manager_with_array_events(
            [_make_array_update("STARTED"), _make_array_update("STOPPED")],
        )
        await manager._handle_array_updates()

        assert storage_coordinator.async_request_refresh.call_count == 2

    @pytest.mark.asyncio
    async def test_repeated_state_does_not_retrigger(self) -> None:
        """Events repeating the already-known state are ignored."""
        manager, storage_coordinator = self._manager_with_array_events(
            [
                _make_array_update("STARTED"),
                _make_array_update("STARTED"),
                _make_array_update(None),
                _make_array_update("STARTED"),
            ],
        )
        await manager._handle_array_updates()

        storage_coordinator.async_request_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_storage_coordinator_is_safe(self) -> None:
        """Without a storage coordinator, events are consumed without error."""

        async def mock_subscribe() -> Any:
            yield _make_array_update("STARTED")

        api_client = AsyncMock()
        api_client.subscribe_array_updates = mock_subscribe

        manager = _make_manager(api_client=api_client)
        manager._running = True
        await manager._handle_array_updates()


# =============================================================================
# UnraidWebSocketManager — Debounce Tests
# =============================================================================


class TestRefreshDebounce:
    """Tests for WebSocket-triggered coordinator refresh debouncing."""

    @pytest.mark.asyncio
    async def test_ups_first_event_triggers_refresh(self) -> None:
        """First UPS WS event always triggers a system refresh."""
        update = MagicMock()

        async def mock_subscribe() -> Any:
            yield update

        system_coordinator = AsyncMock()

        system_coordinator.request_ups_query = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True

        with patch(
            "custom_components.unraid.websocket.time.monotonic", return_value=100.0
        ):
            await manager._handle_ups_updates()

        system_coordinator.async_request_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_ups_rapid_events_debounced(self) -> None:
        """UPS WS events within cooldown window are suppressed."""
        update1 = MagicMock()
        update2 = MagicMock()

        async def mock_subscribe() -> Any:
            yield update1
            yield update2

        system_coordinator = AsyncMock()

        system_coordinator.request_ups_query = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client,
            system_coordinator=system_coordinator,
        )
        manager._running = True

        # First call at t=100 triggers; second at t=107 → still in cooldown.
        with patch(
            "custom_components.unraid.websocket.time.monotonic",
            side_effect=[100.0, 100.0, 107.0],
        ):
            await manager._handle_ups_updates()

        system_coordinator.async_request_refresh.assert_called_once()


# =============================================================================
# UnraidWebSocketManager — Reconnection Tests
# =============================================================================


class TestReconnection:
    """Tests for WebSocket reconnection behavior."""

    @pytest.mark.asyncio
    async def test_auth_error_stops_subscription(self) -> None:
        """Test that authentication errors stop the subscription permanently."""
        call_count = 0

        async def failing_handler() -> None:
            nonlocal call_count
            call_count += 1
            raise UnraidAuthenticationError("Auth failed")

        manager = _make_manager()
        manager._running = True

        await manager._run_subscription("test", failing_handler)

        # Should only be called once (no retry on auth error)
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_connection_error_retries(self) -> None:
        """Test that connection errors cause reconnection with backoff."""
        call_count = 0

        async def failing_handler() -> None:
            nonlocal call_count
            call_count += 1
            if call_count >= 3:
                # Stop after 3 attempts
                manager._running = False
                return
            raise UnraidConnectionError("Connection lost")

        manager = _make_manager()
        manager._running = True

        with patch("custom_components.unraid.websocket.asyncio.sleep") as mock_sleep:
            mock_sleep.return_value = None  # Don't actually sleep
            await manager._run_subscription("test", failing_handler)

        # Should have retried after first two failures
        assert call_count == 3
        # Should have slept between retries with backoff
        assert mock_sleep.call_count >= 2

    @pytest.mark.asyncio
    async def test_cancelled_error_stops_cleanly(self) -> None:
        """Test that CancelledError stops without retry."""
        call_count = 0

        async def cancelled_handler() -> None:
            nonlocal call_count
            call_count += 1
            raise asyncio.CancelledError

        manager = _make_manager()
        manager._running = True

        await manager._run_subscription("test", cancelled_handler)

        assert call_count == 1


# =============================================================================
# UnraidWebSocketManager — Notification Subscription Tests
# =============================================================================


class TestNotificationSubscription:
    """Tests for the notification_added WebSocket subscription."""

    @pytest.mark.asyncio
    async def test_notification_triggers_refresh(self) -> None:
        """A notification event triggers a system coordinator refresh."""
        notification = MagicMock()
        notification.importance = "WARNING"
        notification.title = "Test"

        async def mock_subscribe() -> Any:
            yield notification

        system_coordinator = AsyncMock()
        api_client = AsyncMock()
        api_client.subscribe_notification_added = mock_subscribe

        manager = _make_manager(
            api_client=api_client, system_coordinator=system_coordinator
        )
        manager._running = True
        await manager._handle_notification_added()

        system_coordinator.async_request_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_notification_rapid_events_debounced(self) -> None:
        """Notification events within the cooldown window are suppressed."""

        async def mock_subscribe() -> Any:
            yield MagicMock(importance="INFO", title="a")
            yield MagicMock(importance="INFO", title="b")

        system_coordinator = AsyncMock()
        api_client = AsyncMock()
        api_client.subscribe_notification_added = mock_subscribe

        manager = _make_manager(
            api_client=api_client, system_coordinator=system_coordinator
        )
        manager._running = True

        with patch(
            "custom_components.unraid.websocket.time.monotonic",
            side_effect=[100.0, 100.0, 103.0],
        ):
            await manager._handle_notification_added()

        system_coordinator.async_request_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_notification_stops_when_not_running(self) -> None:
        """Events after stop are not processed."""

        async def mock_subscribe() -> Any:
            yield MagicMock(importance="INFO", title="a")

        system_coordinator = AsyncMock()
        api_client = AsyncMock()
        api_client.subscribe_notification_added = mock_subscribe

        manager = _make_manager(
            api_client=api_client, system_coordinator=system_coordinator
        )
        manager._running = False
        await manager._handle_notification_added()

        system_coordinator.async_request_refresh.assert_not_called()


# =============================================================================
# UnraidWebSocketManager — Additional Reconnection / Skip Tests
# =============================================================================


class TestSubscriptionEdgeCases:
    """Edge case coverage for the subscription runner and handlers."""

    @pytest.mark.asyncio
    async def test_unexpected_error_retries(self) -> None:
        """Unexpected exceptions are logged and the subscription retries."""
        calls = 0

        async def flaky_handler() -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                msg = "boom"
                raise ValueError(msg)
            raise asyncio.CancelledError

        manager = _make_manager()
        manager._running = True

        with (
            patch("custom_components.unraid.websocket.WS_INITIAL_RETRY_DELAY", 0),
            patch("asyncio.sleep", new=AsyncMock()),
        ):
            await manager._run_subscription("test", flaky_handler)

        assert calls == 2

    @pytest.mark.asyncio
    async def test_unexpected_error_stops_when_not_running(self) -> None:
        """Unexpected exception with manager stopped exits the loop."""

        async def failing_handler() -> None:
            manager._running = False
            msg = "boom"
            raise ValueError(msg)

        manager = _make_manager()
        manager._running = True
        await manager._run_subscription("test", failing_handler)

    @pytest.mark.asyncio
    async def test_connection_error_stops_when_not_running(self) -> None:
        """Connection error with manager stopped exits without retry."""

        async def failing_handler() -> None:
            manager._running = False
            raise UnraidConnectionError("gone")

        manager = _make_manager()
        manager._running = True
        await manager._run_subscription("test", failing_handler)

    @pytest.mark.asyncio
    async def test_container_stats_skips_when_not_running(self) -> None:
        """Container stats events after stop are not stored."""

        async def mock_subscribe() -> Any:
            yield _make_container_stats("c1")

        api_client = AsyncMock()
        api_client.subscribe_container_stats = mock_subscribe

        manager = _make_manager(api_client=api_client)
        manager._running = False
        await manager._handle_container_stats()

        assert manager.container_stats.stats == {}

    @pytest.mark.asyncio
    async def test_ups_update_skips_when_not_running(self) -> None:
        """UPS events after stop are not processed."""

        async def mock_subscribe() -> Any:
            yield MagicMock()

        system_coordinator = AsyncMock()

        system_coordinator.request_ups_query = MagicMock()
        api_client = AsyncMock()
        api_client.subscribe_ups_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client, system_coordinator=system_coordinator
        )
        manager._running = False
        await manager._handle_ups_updates()

        system_coordinator.async_request_refresh.assert_not_called()

    @pytest.mark.asyncio
    async def test_array_updates_skip_when_not_running(self) -> None:
        """Array events after stop are not processed."""

        async def mock_subscribe() -> Any:
            yield _make_array_update("STARTED")

        storage_coordinator = AsyncMock()
        api_client = AsyncMock()
        api_client.subscribe_array_updates = mock_subscribe

        manager = _make_manager(
            api_client=api_client, storage_coordinator=storage_coordinator
        )
        manager._running = False
        await manager._handle_array_updates()

        storage_coordinator.async_request_refresh.assert_not_called()

    @pytest.mark.asyncio
    async def test_start_uses_config_entry_background_task(self) -> None:
        """Use config_entry.async_create_background_task when hass and entry are set."""
        created_tasks: list[asyncio.Task[None]] = []

        def fake_bg_task(_hass: Any, coro: Any, *, name: str) -> asyncio.Task[None]:
            task: asyncio.Task[None] = asyncio.create_task(coro, name=name)
            created_tasks.append(task)
            return task

        hass = MagicMock()
        entry = MagicMock()
        entry.async_create_background_task = MagicMock(side_effect=fake_bg_task)
        api = AsyncMock()
        api.subscribe_container_stats = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_ups_updates = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_notification_added = AsyncMock(side_effect=asyncio.CancelledError)
        api.subscribe_array_updates = AsyncMock(side_effect=asyncio.CancelledError)

        manager = UnraidWebSocketManager(
            api_client=api,
            system_coordinator=MagicMock(),
            server_name="TestServer",
            hass=hass,
            config_entry=entry,
        )
        await manager.async_start()
        assert entry.async_create_background_task.call_count == 4
        assert len(created_tasks) == 4
        await manager.async_stop()

    @pytest.mark.asyncio
    async def test_container_stats_evicts_oldest_entries_beyond_cap(self) -> None:
        """Container stats map evicts oldest entries (LRU) when cap is exceeded."""

        async def mock_subscribe() -> Any:
            yield _make_container_stats("c1", cpu_percent=1.0)
            yield _make_container_stats("c2", cpu_percent=2.0)
            # Refresh c1 so c2 becomes oldest
            yield _make_container_stats("c1", cpu_percent=1.5)
            yield _make_container_stats("c3", cpu_percent=3.0)

        api = AsyncMock()
        api.subscribe_container_stats = mock_subscribe
        manager = _make_manager(api_client=api)
        manager._running = True

        with patch(
            "custom_components.unraid.websocket.WS_MAX_CONTAINER_STATS_ENTRIES", 2
        ):
            await manager._handle_container_stats()

        assert list(manager.container_stats.stats) == ["c1", "c3"]
        assert manager.container_stats.stats["c1"].cpuPercent == 1.5

    @pytest.mark.asyncio
    async def test_container_stats_expands_cap_for_large_live_inventory(self) -> None:
        """Servers with more live containers than the base cap keep all live samples."""

        async def mock_subscribe() -> Any:
            yield _make_container_stats("stale-0", cpu_percent=0.5)
            yield _make_container_stats("live-1", cpu_percent=1.0)
            yield _make_container_stats("live-2", cpu_percent=2.0)
            yield _make_container_stats("live-3", cpu_percent=3.0)

        api = AsyncMock()
        api.subscribe_container_stats = mock_subscribe
        system_coordinator = MagicMock()
        system_coordinator.data = MagicMock()
        system_coordinator.data.containers = [MagicMock(), MagicMock(), MagicMock()]
        manager = _make_manager(api_client=api, system_coordinator=system_coordinator)
        manager._running = True

        with patch(
            "custom_components.unraid.websocket.WS_MAX_CONTAINER_STATS_ENTRIES", 2
        ):
            await manager._handle_container_stats()

        assert list(manager.container_stats.stats) == ["live-1", "live-2", "live-3"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("sub_name", "client_method", "handler_name"),
        [
            (
                "notification_added",
                "subscribe_notification_added",
                "_handle_notification_added",
            ),
            (
                "container_stats",
                "subscribe_container_stats",
                "_handle_container_stats",
            ),
            (
                "ups_updates",
                "subscribe_ups_updates",
                "_handle_ups_updates",
            ),
            (
                "array_updates",
                "subscribe_array_updates",
                "_handle_array_updates",
            ),
        ],
    )
    async def test_subscription_connection_error_logs_debug_and_backs_off(
        self,
        caplog: pytest.LogCaptureFixture,
        sub_name: str,
        client_method: str,
        handler_name: str,
    ) -> None:
        """UnraidConnectionError logs at DEBUG with backoff and no ERROR (#520)."""
        attempts = 0

        async def flaky_subscription() -> Any:
            nonlocal attempts
            attempts += 1
            if attempts <= 2:
                raise UnraidConnectionError(
                    "WebSocket connection lost during subscription: "
                    "Cannot write to closing transport"
                )
            manager._running = False
            if False:
                yield  # pragma: no cover

        api = AsyncMock()
        setattr(api, client_method, flaky_subscription)
        manager = _make_manager(api_client=api)
        manager._running = True

        with (
            caplog.at_level(logging.DEBUG, logger="custom_components.unraid.websocket"),
            patch(
                "custom_components.unraid.websocket.asyncio.sleep", new=AsyncMock()
            ) as mock_sleep,
        ):
            await manager._run_subscription(sub_name, getattr(manager, handler_name))

        assert attempts == 3
        assert [call.args[0] for call in mock_sleep.await_args_list] == [
            WS_INITIAL_RETRY_DELAY,
            WS_INITIAL_RETRY_DELAY * WS_RETRY_BACKOFF_FACTOR,
        ]
        debug_messages = [
            rec.message for rec in caplog.records if rec.levelno == logging.DEBUG
        ]
        assert any(
            f"WebSocket {sub_name} disconnected for TestServer" in msg
            and "Cannot write to closing transport" in msg
            for msg in debug_messages
        )
        assert not [rec for rec in caplog.records if rec.levelno >= logging.WARNING]
        assert not [rec for rec in caplog.records if rec.exc_info is not None]
