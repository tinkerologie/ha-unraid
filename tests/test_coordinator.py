"""Coordinator tests for the Unraid integration (using unraid-api library)."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from unraid_api.exceptions import (
    UnraidAPIError,
    UnraidAuthenticationError,
    UnraidConnectionError,
    UnraidTimeoutError,
)
from unraid_api.models import (
    ArrayCapacity,
    ArrayDisk,
    CapacityKilobytes,
    DockerContainer,
    NotificationOverview,
    NotificationOverviewCounts,
    ParityHistoryEntry,
    ServerInfo,
    Share,
    SystemMetrics,
    UnraidArray,
    UPSDevice,
    VmDomain,
)

from custom_components.unraid.const import (
    CONF_ENABLE_UPS_MONITORING,
    DOCKER_POLL_INTERVAL,
    SYSTEM_POLL_INTERVAL,
    UPS_BACKOFF_FAILURE_THRESHOLD,
    UPS_BACKOFF_INTERVAL,
)
from custom_components.unraid.coordinator import (
    UnraidInfraCoordinator,
    UnraidStorageCoordinator,
    UnraidSystemCoordinator,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

# =============================================================================
# Helper Functions to Create Test Models
# =============================================================================


def make_server_info(**kwargs: Any) -> ServerInfo:
    """Create a ServerInfo model for testing."""
    defaults = {
        "uuid": "abc-123",
        "hostname": "tower",
        "sw_version": "7.2.4",
        "api_version": "4.31.1",
        "cpu_brand": "AMD Ryzen 7",
        "cpu_cores": 8,
        "cpu_threads": 16,
    }
    defaults.update(kwargs)
    return ServerInfo(**defaults)


def make_system_metrics(**kwargs: Any) -> SystemMetrics:
    """Create a SystemMetrics model for testing."""
    defaults = {
        "cpu_percent": 25.5,
        "memory_percent": 50.0,
        "memory_total": 17179869184,
        "memory_used": 8589934592,
        "uptime": 86400,
    }
    defaults.update(kwargs)
    return SystemMetrics(**defaults)


def make_notification_overview(**kwargs: Any) -> NotificationOverview:
    """Create a NotificationOverview model for testing."""
    unread = kwargs.pop("unread", None)
    if unread is None:
        unread = NotificationOverviewCounts(total=0)
    return NotificationOverview(unread=unread)


def make_docker_container(**kwargs: Any) -> DockerContainer:
    """Create a DockerContainer model for testing."""
    defaults = {
        "id": "container123",
        "name": "plex",  # Required field
        "names": ["/plex"],
        "image": "linuxserver/plex",
        "state": "RUNNING",
    }
    defaults.update(kwargs)
    return DockerContainer(**defaults)


def make_vm(**kwargs: Any) -> VmDomain:
    """Create a VmDomain model for testing."""
    defaults: dict[str, Any] = {
        "id": "vm-uuid-123",
        "name": "windows10",
        "state": "RUNNING",
    }
    defaults.update(kwargs)
    return VmDomain(**defaults)


def make_ups(**kwargs: Any) -> UPSDevice:
    """Create a UPSDevice model for testing."""
    defaults = {
        "id": "ups-1",
        "name": "CyberPower",
        "status": "OL",
    }
    defaults.update(kwargs)
    return UPSDevice(**defaults)


def make_array(**kwargs: Any) -> UnraidArray:
    """Create an UnraidArray model for testing."""
    defaults = {
        "state": "STARTED",
        "capacity": ArrayCapacity(
            kilobytes=CapacityKilobytes(total=1000000, used=400000, free=600000)
        ),
        "disks": [],
        "parities": [],
        "caches": [],
    }
    defaults.update(kwargs)
    return UnraidArray(**defaults)


def make_disk(**kwargs: Any) -> ArrayDisk:
    """Create an ArrayDisk model for testing."""
    defaults = {
        "id": "disk1",
        "device": "sda",
        "name": "Disk 1",
        "type": "DATA",
        "status": "DISK_OK",
    }
    defaults.update(kwargs)
    return ArrayDisk(**defaults)


def make_share(**kwargs: Any) -> Share:
    """Create a Share model for testing."""
    defaults = {
        "id": "share-user",
        "name": "user",
        "free_bytes": 500000000,
        "total_bytes": 1000000000,
    }
    defaults.update(kwargs)
    return Share(**defaults)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_api_client():
    """Create a mock API client with AsyncMock methods for library calls."""
    client = MagicMock()
    # All methods that the coordinator uses are async
    client.get_server_info = AsyncMock(return_value=make_server_info())
    client.get_system_metrics_safe = AsyncMock(return_value=make_system_metrics())
    client.get_system_metrics = AsyncMock(return_value=make_system_metrics())
    client.get_notification_overview = AsyncMock(
        return_value=make_notification_overview()
    )
    client.typed_get_containers_safe = AsyncMock(return_value=[])
    client.get_container_update_statuses = AsyncMock(return_value=[])
    client.get_network_metrics = AsyncMock(return_value=[])
    client.typed_get_vms = AsyncMock(return_value=[])
    client.typed_get_ups_devices = AsyncMock(return_value=[])
    client.typed_get_array = AsyncMock(return_value=make_array())
    client.typed_get_shares = AsyncMock(return_value=[])
    client.get_parity_history = AsyncMock(return_value=[])
    client.typed_get_services = AsyncMock(return_value=[])
    client.typed_get_registration = AsyncMock(return_value=None)
    client.typed_get_cloud = AsyncMock(return_value=None)
    client.typed_get_connect = AsyncMock(return_value=None)
    client.typed_get_remote_access = AsyncMock(return_value=None)
    client.typed_get_vars = AsyncMock(return_value=None)
    client.get_installed_unraid_plugins = AsyncMock(return_value=[])
    client.query = AsyncMock(return_value={"installedUnraidPlugins": []})
    client.typed_get_network = AsyncMock(return_value=None)
    client.typed_get_network_interfaces = AsyncMock(return_value=[])
    client.get_plugin_install_operations = AsyncMock(return_value=[])
    client.update_container_autostart = AsyncMock(return_value=True)
    client.clear_array_disk_statistics = AsyncMock(return_value=True)
    client.recalculate_notification_overview = AsyncMock(return_value=True)
    client.typed_get_notifications = AsyncMock(return_value=[])
    client.close = AsyncMock()
    client.archive_all_notifications = AsyncMock(return_value={})
    client.delete_all_notifications = AsyncMock(return_value={})
    return client


# =============================================================================
# Initialization Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_initialization(
    hass, mock_api_client, mock_config_entry
):
    """Test UnraidSystemCoordinator initializes with default 30s interval."""
    coordinator = UnraidSystemCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
        server_info=make_server_info(),
    )

    assert coordinator.name == "tower System"
    assert coordinator.update_interval == timedelta(seconds=30)
    assert coordinator.api_client == mock_api_client


@pytest.mark.asyncio
async def test_system_coordinator_fixed_interval(
    hass, mock_api_client, mock_config_entry
):
    """
    Test UnraidSystemCoordinator uses fixed 30s interval per HA Core guidelines.

    Polling intervals are not user-configurable. Users can use the
    homeassistant.update_entity service for custom refresh rates.
    """
    # Options should not affect the polling interval
    mock_config_entry.options = {"some_option": "value"}

    coordinator = UnraidSystemCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
        server_info=make_server_info(),
    )

    # Should always be 30 seconds regardless of options
    assert coordinator.update_interval == timedelta(seconds=30)


@pytest.mark.asyncio
async def test_storage_coordinator_initialization(
    hass, mock_api_client, mock_config_entry
):
    """Test UnraidStorageCoordinator initializes with default 5min interval."""
    coordinator = UnraidStorageCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
    )

    assert coordinator.name == "tower Storage"
    assert coordinator.update_interval == timedelta(seconds=300)
    assert coordinator.api_client == mock_api_client


@pytest.mark.asyncio
async def test_storage_coordinator_fixed_interval(
    hass, mock_api_client, mock_config_entry
):
    """
    Test UnraidStorageCoordinator uses fixed 5min interval per HA Core guidelines.

    Polling intervals are not user-configurable. Users can use the
    homeassistant.update_entity service for custom refresh rates.
    """
    # Options should not affect the polling interval
    mock_config_entry.options = {"some_option": "value"}

    coordinator = UnraidStorageCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
    )

    # Should always be 300 seconds (5 minutes) regardless of options
    assert coordinator.update_interval == timedelta(seconds=300)


@pytest.mark.asyncio
async def test_infra_coordinator_initialization(
    hass, mock_api_client, mock_config_entry
):
    """Test UnraidInfraCoordinator initializes with default 15min interval."""
    coordinator = UnraidInfraCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
    )

    assert coordinator.name == "tower Infrastructure"
    assert coordinator.update_interval == timedelta(seconds=900)
    assert coordinator.api_client == mock_api_client


# =============================================================================
# System Coordinator Success Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_fetch_success(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator successfully fetches data."""
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    # Returns UnraidSystemData dataclass with library models
    assert data.info is not None
    assert data.metrics is not None
    assert data.info.uuid == "abc-123"
    assert data.metrics.cpu_percent == 25.5
    # Server info is captured once at setup and reused, not re-queried per poll.
    mock_api_client.get_server_info.assert_not_called()
    mock_api_client.get_system_metrics_safe.assert_called_once()


@pytest.mark.asyncio
async def test_system_coordinator_queries_all_endpoints(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator queries all required endpoints."""
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    await coordinator._async_update_data()

    # Verify all required library methods were called. Server info is captured
    # once at setup and reused, so it is not queried during a poll.
    mock_api_client.get_server_info.assert_not_called()
    mock_api_client.get_system_metrics_safe.assert_called_once()
    mock_api_client.get_notification_overview.assert_called_once()
    mock_api_client.typed_get_containers_safe.assert_called_once()
    mock_api_client.typed_get_vms.assert_called_once()
    mock_api_client.typed_get_ups_devices.assert_called_once()
    mock_api_client.typed_get_vars.assert_called_once()


@pytest.mark.asyncio
async def test_system_coordinator_throttles_docker_query(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """Docker container list is reused between polls until the interval elapses."""
    fake_time = {"now": 1000.0}
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: fake_time["now"],
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First poll fetches Docker data.
    await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 1

    # A poll shortly after reuses the cached containers (no new Docker query),
    # while metrics are still refreshed every poll.
    fake_time["now"] += 30
    data = await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 1
    assert mock_api_client.get_system_metrics_safe.call_count == 2
    assert data.containers == coordinator._cached_containers

    # Once the Docker interval elapses, the list is fetched again.
    fake_time["now"] += DOCKER_POLL_INTERVAL
    await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 2


@pytest.mark.asyncio
async def test_system_coordinator_force_docker_refresh(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """A forced Docker refresh re-fetches containers even within the interval."""
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: 5000.0,
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 1

    # Without forcing, the throttle skips the Docker query at the same timestamp.
    await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 1

    # Forcing the flag (as container control actions do) re-fetches immediately.
    coordinator._force_docker_refresh = True
    await coordinator._async_update_data()
    assert mock_api_client.typed_get_containers_safe.call_count == 2
    assert coordinator._force_docker_refresh is False


@pytest.mark.asyncio
async def test_system_coordinator_sets_mover_active_from_vars(
    hass, mock_api_client, mock_config_entry
):
    """Test mover active state is populated from vars in system coordinator."""
    mock_api_client.typed_get_vars.return_value = MagicMock(share_mover_active=True)

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.mover_active is True


@pytest.mark.asyncio
async def test_system_coordinator_parses_docker_containers(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator correctly parses Docker container data."""
    mock_api_client.typed_get_containers_safe.return_value = [
        make_docker_container(id="c1", names=["/plex"], state="RUNNING"),
        make_docker_container(id="c2", names=["/sonarr"], state="EXITED"),
    ]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert len(data.containers) == 2
    assert data.containers[0].names == ["/plex"]
    assert data.containers[0].state == "RUNNING"
    assert data.containers[1].names == ["/sonarr"]


@pytest.mark.asyncio
async def test_system_coordinator_parses_vms(hass, mock_api_client, mock_config_entry):
    """Test system coordinator correctly parses VM data."""
    mock_api_client.typed_get_vms.return_value = [
        make_vm(name="windows10", state="RUNNING"),
        make_vm(name="ubuntu", state="SHUTOFF"),
    ]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert len(data.vms) == 2
    assert data.vms[0].name == "windows10"
    assert data.vms[0].state == "RUNNING"
    assert data.vms[1].state == "SHUTOFF"


@pytest.mark.asyncio
async def test_system_coordinator_parses_ups_devices(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator correctly parses UPS device data."""
    from unraid_api.models import UPSBattery

    mock_api_client.typed_get_ups_devices.return_value = [
        make_ups(name="CyberPower", status="OL", battery=UPSBattery(chargeLevel=100.0)),
    ]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert len(data.ups_devices) == 1
    assert data.ups_devices[0].name == "CyberPower"
    assert data.ups_devices[0].battery.chargeLevel == 100.0


@pytest.mark.asyncio
async def test_system_coordinator_parses_notifications(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator correctly parses notification count."""
    mock_api_client.get_notification_overview.return_value = make_notification_overview(
        unread=NotificationOverviewCounts(total=5)
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data.notifications_unread == 5
    assert data.notification_overview is not None
    assert data.notification_overview.unread.total == 5


# =============================================================================
# System Coordinator Error Handling Tests
# =============================================================================


@pytest.mark.asyncio
async def test_coordinator_authentication_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test coordinator handles authentication errors with ConfigEntryAuthFailed."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(ConfigEntryAuthFailed, match="Authentication failed"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_connection_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test coordinator handles connection errors with UpdateFailed."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidConnectionError(
        "Connection refused"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_timeout_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test coordinator handles timeout errors with UpdateFailed."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidTimeoutError(
        "Request timeout"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_api_error_handling(hass, mock_api_client, mock_config_entry):
    """Test coordinator handles API errors with UpdateFailed."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidAPIError(
        "API error occurred"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UpdateFailed, match="API error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_system_coordinator_http_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles HTTP errors with UpdateFailed."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidConnectionError(
        "HTTP 500"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


# =============================================================================
# Optional Query Failure Handling Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_handles_docker_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles Docker query failure gracefully."""
    mock_api_client.typed_get_containers_safe.side_effect = UnraidAPIError(
        "Docker not available"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    # Should still return data with empty containers list
    assert data is not None
    assert data.containers == []
    assert data.info is not None


@pytest.mark.asyncio
async def test_system_coordinator_handles_vms_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles VM query failure gracefully."""
    mock_api_client.typed_get_vms.side_effect = UnraidAPIError("VMs not enabled")

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    # Should still return data with empty VMs list
    assert data is not None
    assert data.vms == []
    assert data.info is not None


@pytest.mark.asyncio
async def test_system_coordinator_handles_ups_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles UPS query failure gracefully."""
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError(
        "No UPS configured"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    # Should still return data with empty UPS list
    assert data is not None
    assert data.ups_devices == []
    assert data.info is not None


@pytest.mark.asyncio
async def test_system_coordinator_skips_ups_query_when_monitoring_disabled(
    hass, mock_api_client, mock_config_entry
):
    """With UPS monitoring off, the UPS query never runs (#469)."""
    mock_config_entry.options = {CONF_ENABLE_UPS_MONITORING: False}
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    coordinator.request_ups_query()
    for _ in range(UPS_BACKOFF_FAILURE_THRESHOLD + 1):
        data = await coordinator._async_update_data()

    mock_api_client.typed_get_ups_devices.assert_not_called()
    assert data.ups_devices == []
    assert coordinator.ups_monitoring_enabled is False


@pytest.mark.asyncio
async def test_system_coordinator_backs_off_ups_query_without_ups(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """Repeated UPS failures with no UPS seen slow the UPS query down."""
    fake_time = {"now": 1000.0}
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: fake_time["now"],
    )
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError(
        "No UPS data returned from apcaccess"
    )
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # Each poll queries the UPS until the failure threshold is reached.
    for _ in range(UPS_BACKOFF_FAILURE_THRESHOLD):
        await coordinator._async_update_data()
        fake_time["now"] += SYSTEM_POLL_INTERVAL
    assert (
        mock_api_client.typed_get_ups_devices.call_count
        == UPS_BACKOFF_FAILURE_THRESHOLD
    )
    assert coordinator._ups_backoff_active is True

    # During the backoff interval, polls skip the UPS query. Other data still
    # refreshes on each poll.
    metrics_calls = mock_api_client.get_system_metrics_safe.call_count
    data = await coordinator._async_update_data()
    assert (
        mock_api_client.typed_get_ups_devices.call_count
        == UPS_BACKOFF_FAILURE_THRESHOLD
    )
    assert mock_api_client.get_system_metrics_safe.call_count == metrics_calls + 1
    assert data.ups_devices == []
    assert coordinator.optional_query_status["ups_devices"] is False

    # After the backoff interval, the UPS query runs again.
    fake_time["now"] += UPS_BACKOFF_INTERVAL
    await coordinator._async_update_data()
    assert (
        mock_api_client.typed_get_ups_devices.call_count
        == UPS_BACKOFF_FAILURE_THRESHOLD + 1
    )
    assert coordinator._ups_backoff_active is True


@pytest.mark.asyncio
async def test_system_coordinator_ups_backoff_ends_when_ups_found(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """A UPS found on a backoff retry restores the UPS query on each poll."""
    fake_time = {"now": 1000.0}
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: fake_time["now"],
    )
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError("No UPS")
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    for _ in range(UPS_BACKOFF_FAILURE_THRESHOLD):
        await coordinator._async_update_data()
        fake_time["now"] += SYSTEM_POLL_INTERVAL
    assert coordinator._ups_backoff_active is True

    mock_api_client.typed_get_ups_devices.side_effect = None
    mock_api_client.typed_get_ups_devices.return_value = [make_ups()]
    fake_time["now"] += UPS_BACKOFF_INTERVAL
    data = await coordinator._async_update_data()
    assert len(data.ups_devices) == 1
    assert coordinator._ups_backoff_active is False

    calls = mock_api_client.typed_get_ups_devices.call_count
    fake_time["now"] += SYSTEM_POLL_INTERVAL
    await coordinator._async_update_data()
    assert mock_api_client.typed_get_ups_devices.call_count == calls + 1


@pytest.mark.asyncio
async def test_system_coordinator_no_ups_backoff_after_ups_seen(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """A known UPS keeps the UPS query on each poll, even after failures."""
    fake_time = {"now": 1000.0}
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: fake_time["now"],
    )
    mock_api_client.typed_get_ups_devices.return_value = [make_ups()]
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    await coordinator._async_update_data()

    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError(
        "apcupsd stopped"
    )
    polls = UPS_BACKOFF_FAILURE_THRESHOLD + 2
    for _ in range(polls):
        fake_time["now"] += SYSTEM_POLL_INTERVAL
        data = await coordinator._async_update_data()
    assert mock_api_client.typed_get_ups_devices.call_count == 1 + polls
    assert coordinator._ups_backoff_active is False
    # The last known-good UPS stays in the data.
    assert len(data.ups_devices) == 1


@pytest.mark.asyncio
async def test_system_coordinator_ups_success_without_devices_resets_failures(
    hass, mock_api_client, mock_config_entry
):
    """A successful empty UPS result resets the failure count."""
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError("No UPS")
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    for _ in range(UPS_BACKOFF_FAILURE_THRESHOLD - 1):
        await coordinator._async_update_data()

    mock_api_client.typed_get_ups_devices.side_effect = None
    mock_api_client.typed_get_ups_devices.return_value = []
    await coordinator._async_update_data()

    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError("No UPS")
    await coordinator._async_update_data()
    assert coordinator._ups_backoff_active is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [UnraidConnectionError("down"), UnraidTimeoutError("slow")],
)
async def test_system_coordinator_transient_ups_errors_do_not_back_off(
    hass, mock_api_client, mock_config_entry, error
):
    """Connection errors and timeouts do not count toward the UPS backoff."""
    mock_api_client.typed_get_ups_devices.side_effect = error
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    polls = UPS_BACKOFF_FAILURE_THRESHOLD + 2
    for _ in range(polls):
        await coordinator._async_update_data()
    assert coordinator._ups_backoff_active is False
    assert mock_api_client.typed_get_ups_devices.call_count == polls


@pytest.mark.asyncio
async def test_system_coordinator_request_ups_query_skips_backoff_wait(
    hass, mock_api_client, mock_config_entry, monkeypatch
):
    """request_ups_query() makes the next poll query UPS during backoff."""
    fake_time = {"now": 1000.0}
    monkeypatch.setattr(
        "custom_components.unraid.coordinator.time.monotonic",
        lambda: fake_time["now"],
    )
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAPIError("No UPS")
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    for _ in range(UPS_BACKOFF_FAILURE_THRESHOLD):
        await coordinator._async_update_data()
        fake_time["now"] += SYSTEM_POLL_INTERVAL
    assert coordinator._ups_backoff_active is True

    mock_api_client.typed_get_ups_devices.side_effect = None
    mock_api_client.typed_get_ups_devices.return_value = [make_ups()]
    coordinator.request_ups_query()
    data = await coordinator._async_update_data()
    assert len(data.ups_devices) == 1
    assert coordinator._ups_backoff_active is False


@pytest.mark.asyncio
async def test_system_coordinator_optional_docker_auth_error_reraised(
    hass, mock_api_client, mock_config_entry
):
    """Test optional Docker query re-raises auth errors."""
    mock_api_client.typed_get_containers_safe.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_docker()


@pytest.mark.asyncio
async def test_system_coordinator_optional_vms_auth_error_reraised(
    hass, mock_api_client, mock_config_entry
):
    """Test optional VM query re-raises auth errors."""
    mock_api_client.typed_get_vms.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_vms()


@pytest.mark.asyncio
async def test_system_coordinator_optional_ups_auth_error_reraised(
    hass, mock_api_client, mock_config_entry
):
    """Test optional UPS query re-raises auth errors."""
    mock_api_client.typed_get_ups_devices.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_ups()


# =============================================================================
# Connection Recovery Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_connection_recovery(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator logs recovery after previous failure."""
    # First call fails
    mock_api_client.get_system_metrics_safe.side_effect = UnraidConnectionError(
        "Connection refused"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First update fails
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    # Mark as previously unavailable
    assert coordinator._previously_unavailable is True

    # Second call succeeds
    mock_api_client.get_system_metrics_safe.side_effect = None
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics()

    # Second update succeeds
    data = await coordinator._async_update_data()

    assert data is not None
    assert coordinator._previously_unavailable is False


# =============================================================================
# Storage Coordinator Tests
# =============================================================================


@pytest.mark.asyncio
async def test_storage_coordinator_fetch_success(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator successfully fetches data."""
    mock_api_client.typed_get_array.return_value = make_array(
        state="STARTED",
        capacity=ArrayCapacity(
            kilobytes=CapacityKilobytes(total=1000000, used=400000, free=600000)
        ),
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    # Returns UnraidStorageData dataclass
    assert data.array_state == "STARTED"
    assert data.capacity is not None
    assert data.capacity.kilobytes.total == 1000000
    mock_api_client.typed_get_array.assert_called_once()


@pytest.mark.asyncio
async def test_storage_coordinator_queries_all_endpoints(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator queries all required endpoints."""
    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    await coordinator._async_update_data()

    # Verify library methods were called
    mock_api_client.typed_get_array.assert_called_once()
    mock_api_client.typed_get_shares.assert_called_once()
    mock_api_client.get_parity_history.assert_called_once()


@pytest.mark.asyncio
async def test_storage_coordinator_parses_disks_with_type(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator correctly parses disk data with types."""
    mock_api_client.typed_get_array.return_value = make_array(
        disks=[
            make_disk(id="disk1", name="Disk 1", type="DATA"),
            make_disk(id="disk2", name="Disk 2", type="DATA"),
        ],
        parities=[
            make_disk(id="parity1", name="Parity 1", type="PARITY"),
        ],
        caches=[
            make_disk(id="cache1", name="Cache 1", type="CACHE"),
        ],
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert len(data.disks) == 2
    assert len(data.parities) == 1
    assert len(data.caches) == 1
    assert data.disks[0].type == "DATA"
    assert data.parities[0].type == "PARITY"


@pytest.mark.asyncio
async def test_storage_coordinator_parses_shares(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator correctly parses share data."""
    mock_api_client.typed_get_shares.return_value = [
        make_share(name="user", free_bytes=500000000, total_bytes=1000000000),
        make_share(name="media", free_bytes=1000000000, total_bytes=2000000000),
    ]

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert len(data.shares) == 2
    assert data.shares[0].name == "user"
    assert data.shares[1].name == "media"


# =============================================================================
# Storage Coordinator Error Handling Tests
# =============================================================================


@pytest.mark.asyncio
async def test_storage_coordinator_authentication_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles auth errors with ConfigEntryAuthFailed."""
    mock_api_client.typed_get_array.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(ConfigEntryAuthFailed, match="Authentication failed"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_connection_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles connection errors."""
    mock_api_client.typed_get_array.side_effect = UnraidConnectionError(
        "Connection refused"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_timeout_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles timeout errors."""
    mock_api_client.typed_get_array.side_effect = UnraidTimeoutError("Request timeout")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_http_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles HTTP errors."""
    mock_api_client.typed_get_array.side_effect = UnraidConnectionError("HTTP 500")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_runtime_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles RuntimeError as connection error."""
    mock_api_client.typed_get_array.side_effect = RuntimeError("Session is closed")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_api_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles API errors on array query."""
    mock_api_client.typed_get_array.side_effect = UnraidAPIError("Query failed")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="API error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_handles_shares_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles shares query failure gracefully."""
    mock_api_client.typed_get_shares.side_effect = UnraidAPIError("Shares query failed")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    # Should still return data while marking the optional query as failed.
    assert data is not None
    assert data.shares == []
    assert data.array is not None
    assert coordinator.optional_query_status["shares"] is False


@pytest.mark.asyncio
async def test_storage_coordinator_preserves_cached_shares_on_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """A failed optional shares query must not discard the last good snapshot."""
    shares = [make_share(name="media")]
    mock_api_client.typed_get_shares.return_value = shares
    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    first_data = await coordinator._async_update_data()
    assert first_data.shares == shares
    assert coordinator.optional_query_status["shares"] is True

    mock_api_client.typed_get_shares.side_effect = UnraidAPIError("Shares query failed")
    second_data = await coordinator._async_update_data()

    assert second_data.shares == shares
    assert coordinator.optional_query_status["shares"] is False


@pytest.mark.asyncio
async def test_storage_coordinator_optional_shares_auth_error_reraised(
    hass, mock_api_client, mock_config_entry
):
    """Test optional shares query re-raises auth errors."""
    mock_api_client.typed_get_shares.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_shares()


@pytest.mark.asyncio
async def test_storage_coordinator_stores_parity_history(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator stores parity history from API."""
    mock_api_client.get_parity_history.return_value = [
        ParityHistoryEntry(
            date="2025-01-15T10:00:00Z",
            duration=3600,
            speed=150000000,
            status="OK",
            errors=0,
        )
    ]

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert len(data.parity_history) == 1
    assert data.parity_history[0].status == "OK"
    assert data.parity_history[0].errors == 0


@pytest.mark.asyncio
async def test_storage_coordinator_handles_parity_history_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles parity history failure gracefully."""
    mock_api_client.get_parity_history.side_effect = UnraidAPIError(
        "Parity history failed"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    # Should still return data with empty parity history
    assert data is not None
    assert data.parity_history == []
    assert data.array is not None


# =============================================================================
# Storage Coordinator Recovery Tests
# =============================================================================


@pytest.mark.asyncio
async def test_storage_coordinator_connection_recovery(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator logs recovery after previous failure."""
    # First call fails
    mock_api_client.typed_get_array.side_effect = UnraidConnectionError(
        "Connection refused"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    # First update fails
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    # Second call succeeds
    mock_api_client.typed_get_array.side_effect = None
    mock_api_client.typed_get_array.return_value = make_array()

    data = await coordinator._async_update_data()

    assert data is not None
    assert coordinator._previously_unavailable is False


# =============================================================================
# Infrastructure Coordinator Tests
# =============================================================================


@pytest.mark.asyncio
async def test_infra_coordinator_fetch_success(
    hass, mock_api_client, mock_config_entry
):
    """Test infrastructure coordinator successfully fetches data."""
    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.services == []
    assert data.installed_plugins == []
    mock_api_client.typed_get_services.assert_called_once()
    mock_api_client.typed_get_registration.assert_called_once()
    mock_api_client.typed_get_cloud.assert_called_once()
    mock_api_client.typed_get_connect.assert_called_once()
    mock_api_client.typed_get_remote_access.assert_called_once()
    mock_api_client.typed_get_vars.assert_called_once()
    mock_api_client.get_installed_unraid_plugins.assert_called_once()
    mock_api_client.typed_get_network.assert_called_once()


@pytest.mark.asyncio
async def test_infra_coordinator_handles_optional_query_failure(
    hass, mock_api_client, mock_config_entry
):
    """Test infra coordinator handles optional query failures gracefully."""
    mock_api_client.typed_get_services.side_effect = UnraidAPIError(
        "Services not available"
    )

    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.services == []


@pytest.mark.asyncio
async def test_infra_coordinator_authentication_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test infra coordinator raises ConfigEntryAuthFailed on auth errors."""
    mock_api_client.typed_get_services.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(ConfigEntryAuthFailed, match="Authentication failed"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_infra_coordinator_connection_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test infra coordinator handles optional connection errors gracefully."""
    mock_api_client.typed_get_services.side_effect = UnraidConnectionError(
        "Connection refused"
    )

    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    data = await coordinator._async_update_data()
    assert data is not None
    assert data.services == []


@pytest.mark.asyncio
async def test_infra_coordinator_connection_recovery(
    hass, mock_api_client, mock_config_entry
):
    """Test infra coordinator clears unavailable state after auth recovery."""
    mock_api_client.typed_get_services.side_effect = UnraidAuthenticationError(
        "Unauthorized"
    )

    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    mock_api_client.typed_get_services.side_effect = None
    mock_api_client.typed_get_services.return_value = []

    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_infra_coordinator_runtime_error_handling(
    hass, mock_api_client, mock_config_entry
):
    """Test infra coordinator handles RuntimeError as connection error."""
    mock_api_client.typed_get_services.side_effect = RuntimeError("Session is closed")

    coordinator = UnraidInfraCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


# =============================================================================
# Data Refresh Cycle Test
# =============================================================================


@pytest.mark.asyncio
async def test_coordinator_data_refresh_cycle(hass, mock_api_client, mock_config_entry):
    """Test coordinator can perform multiple refresh cycles."""
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First refresh
    data1 = await coordinator._async_update_data()
    assert data1 is not None

    # Update mock to return different values
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics(
        cpu_percent=75.0
    )

    # Second refresh
    data2 = await coordinator._async_update_data()
    assert data2 is not None
    assert data2.metrics.cpu_percent == 75.0


# =============================================================================
# Edge Case Tests
# =============================================================================


@pytest.mark.asyncio
async def test_storage_coordinator_handles_none_capacity(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles array with zero capacity."""
    mock_api_client.typed_get_array.return_value = make_array(
        capacity=ArrayCapacity(kilobytes=CapacityKilobytes(total=0, used=0, free=0))
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.capacity.kilobytes.total == 0


@pytest.mark.asyncio
async def test_system_coordinator_handles_none_ups_list(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles no UPS devices."""
    mock_api_client.typed_get_ups_devices.return_value = []

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.ups_devices == []


@pytest.mark.asyncio
async def test_system_coordinator_handles_zero_notifications(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles zero notification unread."""
    mock_api_client.get_notification_overview.return_value = NotificationOverview(
        unread=NotificationOverviewCounts(total=0)
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.notifications_unread == 0


@pytest.mark.asyncio
async def test_system_coordinator_handles_container_without_names(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles container with empty names list."""
    mock_api_client.typed_get_containers_safe.return_value = [
        make_docker_container(names=[])
    ]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.containers) == 1
    assert data.containers[0].names == []


@pytest.mark.asyncio
async def test_storage_coordinator_handles_none_boot(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles array with no boot device."""
    mock_api_client.typed_get_array.return_value = make_array(boot=None)

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None


# =============================================================================
# Invalid Data Handling Tests (Library Models Handle Validation)
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_handles_invalid_container(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles container data."""
    # Library models handle validation, so we just test with valid data
    mock_api_client.typed_get_containers_safe.return_value = [
        make_docker_container(state="UNKNOWN_STATE")
    ]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.containers) == 1


@pytest.mark.asyncio
async def test_system_coordinator_handles_invalid_vm(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles VM data."""
    mock_api_client.typed_get_vms.return_value = [make_vm(state="UNKNOWN_STATE")]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.vms) == 1


@pytest.mark.asyncio
async def test_system_coordinator_handles_invalid_ups(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles UPS data."""
    mock_api_client.typed_get_ups_devices.return_value = [make_ups(status="UNKNOWN")]

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.ups_devices) == 1


@pytest.mark.asyncio
async def test_storage_coordinator_handles_invalid_disk(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles disk data."""
    mock_api_client.typed_get_array.return_value = make_array(
        disks=[make_disk(status="UNKNOWN_STATUS")]
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.disks) == 1


@pytest.mark.asyncio
async def test_storage_coordinator_handles_invalid_share(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles share data."""
    mock_api_client.typed_get_shares.return_value = [make_share(name="test")]

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert len(data.shares) == 1


@pytest.mark.asyncio
async def test_storage_coordinator_parses_boot_device(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator correctly parses boot device."""
    mock_api_client.typed_get_array.return_value = make_array(
        boot=make_disk(id="flash", name="Flash", type="FLASH")
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.array.boot is not None
    assert data.array.boot.name == "Flash"


@pytest.mark.asyncio
async def test_storage_coordinator_boot_fallback_to_boot_devices(
    hass, mock_api_client, mock_config_entry
):
    """Test storage data boot property falls back to bootDevices when boot is None."""
    array = make_array(boot=None)
    array.bootDevices = [make_disk(id="flash", name="Flash", type="FLASH")]
    mock_api_client.typed_get_array.return_value = array

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )
    data = await coordinator._async_update_data()

    assert data is not None
    assert data.boot is not None
    assert data.boot.name == "Flash"


# =============================================================================
# Error Recovery Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_recovers_after_connection_error(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator recovers after connection error."""
    # First call raises error
    mock_api_client.get_system_metrics_safe.side_effect = UnraidConnectionError(
        "Connection lost"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    # Coordinator should be marked as previously unavailable
    assert coordinator._previously_unavailable is True

    # Restore mock to return valid data
    mock_api_client.get_system_metrics_safe.side_effect = None
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics()

    # Second update should succeed
    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_system_coordinator_recovers_after_timeout(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator recovers after timeout error."""
    # First call raises timeout
    mock_api_client.get_system_metrics_safe.side_effect = UnraidTimeoutError(
        "Request timed out"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    # Restore and verify recovery
    mock_api_client.get_system_metrics_safe.side_effect = None
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics()

    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_system_coordinator_recovers_after_api_error(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator recovers after API error."""
    # First call raises API error
    mock_api_client.get_system_metrics_safe.side_effect = UnraidAPIError("API error")

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    # Restore and verify recovery
    mock_api_client.get_system_metrics_safe.side_effect = None
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics()

    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_storage_coordinator_recovers_after_connection_error(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator recovers after connection error."""
    # First call raises error
    mock_api_client.typed_get_array.side_effect = UnraidConnectionError(
        "Connection lost"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    # Restore mock to return valid data
    mock_api_client.typed_get_array.side_effect = None
    mock_api_client.typed_get_array.return_value = make_array()

    # Second update should succeed
    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_storage_coordinator_recovers_after_timeout(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator recovers after timeout error."""
    # First call raises timeout
    mock_api_client.typed_get_array.side_effect = UnraidTimeoutError(
        "Request timed out"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True

    # Restore and verify recovery
    mock_api_client.typed_get_array.side_effect = None
    mock_api_client.typed_get_array.return_value = make_array()

    data = await coordinator._async_update_data()
    assert data is not None
    assert coordinator._previously_unavailable is False


@pytest.mark.asyncio
async def test_system_coordinator_logs_recovery(
    hass, mock_api_client, mock_config_entry, caplog
):
    """Test system coordinator logs recovery message after reconnection."""
    import logging

    # First call raises error
    mock_api_client.get_system_metrics_safe.side_effect = UnraidConnectionError(
        "Connection lost"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    # Restore mock to return valid data
    mock_api_client.get_system_metrics_safe.side_effect = None
    mock_api_client.get_system_metrics_safe.return_value = make_system_metrics()

    # Second update should succeed and log recovery
    with caplog.at_level(logging.INFO):
        data = await coordinator._async_update_data()

    assert data is not None
    assert (
        "reconnected" in caplog.text.lower()
        or coordinator._previously_unavailable is False
    )


@pytest.mark.asyncio
async def test_storage_coordinator_logs_recovery(
    hass, mock_api_client, mock_config_entry, caplog
):
    """Test storage coordinator logs recovery message after reconnection."""
    import logging

    # First call raises error
    mock_api_client.typed_get_array.side_effect = UnraidConnectionError(
        "Connection lost"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    # First update should fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    # Restore mock to return valid data
    mock_api_client.typed_get_array.side_effect = None
    mock_api_client.typed_get_array.return_value = make_array()

    # Second update should succeed and log recovery
    with caplog.at_level(logging.INFO):
        data = await coordinator._async_update_data()

    assert data is not None
    assert (
        "reconnected" in caplog.text.lower()
        or coordinator._previously_unavailable is False
    )


@pytest.mark.asyncio
async def test_system_coordinator_auth_error_triggers_reauth(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator auth error triggers reauth flow."""
    mock_api_client.get_system_metrics_safe.side_effect = UnraidAuthenticationError(
        "Invalid API key"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    # Auth error should raise ConfigEntryAuthFailed
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True


@pytest.mark.asyncio
async def test_storage_coordinator_auth_error_triggers_reauth(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator auth error triggers reauth flow."""
    mock_api_client.typed_get_array.side_effect = UnraidAuthenticationError(
        "Invalid API key"
    )

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    # Auth error should raise ConfigEntryAuthFailed
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()

    assert coordinator._previously_unavailable is True


@pytest.mark.asyncio
async def test_system_coordinator_runtime_error_handled(
    hass, mock_api_client, mock_config_entry
):
    """Test system coordinator handles RuntimeError as connection error."""
    mock_api_client.get_system_metrics_safe.side_effect = RuntimeError(
        "Session is closed"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_coordinator_runtime_error_handled(
    hass, mock_api_client, mock_config_entry
):
    """Test storage coordinator handles RuntimeError as connection error."""
    mock_api_client.typed_get_array.side_effect = RuntimeError("Session is closed")

    coordinator = UnraidStorageCoordinator(
        hass, mock_api_client, "tower", mock_config_entry
    )

    with pytest.raises(UpdateFailed, match="Connection error"):
        await coordinator._async_update_data()


# =============================================================================
# Notification Action Method Tests
# =============================================================================


@pytest.mark.asyncio
async def test_archive_all_notifications_calls_library(
    hass, mock_api_client, mock_config_entry
):
    """Test archive all notifications delegates to library method."""
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    await coordinator.async_archive_all_notifications()

    mock_api_client.archive_all_notifications.assert_called_once()


@pytest.mark.asyncio
async def test_delete_all_notifications_calls_library(
    hass, mock_api_client, mock_config_entry
):
    """Test delete all notifications delegates to library method."""
    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    await coordinator.async_delete_all_notifications()

    mock_api_client.delete_all_notifications.assert_called_once()


@pytest.mark.asyncio
async def test_archive_all_notifications_propagates_error(
    hass, mock_api_client, mock_config_entry
):
    """Test archive all notifications propagates API errors."""
    mock_api_client.archive_all_notifications.side_effect = UnraidAPIError(
        "Bad Request"
    )

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UnraidAPIError, match="Bad Request"):
        await coordinator.async_archive_all_notifications()


@pytest.mark.asyncio
async def test_delete_all_notifications_propagates_error(
    hass, mock_api_client, mock_config_entry
):
    """Test delete all notifications propagates API errors."""
    mock_api_client.delete_all_notifications.side_effect = UnraidAPIError("Bad Request")

    coordinator = UnraidSystemCoordinator(
        hass, mock_api_client, "tower", mock_config_entry, make_server_info()
    )

    with pytest.raises(UnraidAPIError, match="Bad Request"):
        await coordinator.async_delete_all_notifications()


# =============================================================================
# Action Wrapper Tests
# =============================================================================


def _system_coordinator(
    hass, mock_api_client, mock_config_entry
) -> UnraidSystemCoordinator:
    """Build a system coordinator for wrapper tests."""
    return UnraidSystemCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
        server_info=make_server_info(),
    )


def _storage_coordinator(
    hass, mock_api_client, mock_config_entry
) -> UnraidStorageCoordinator:
    """Build a storage coordinator for wrapper tests."""
    return UnraidStorageCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("wrapper", "client_method", "args"),
    [
        ("async_start_container", "start_container", ("c1",)),
        ("async_stop_container", "stop_container", ("c1",)),
        ("async_restart_container", "restart_container", ("c1",)),
        ("async_pause_container", "pause_container", ("c1",)),
        ("async_unpause_container", "unpause_container", ("c1",)),
        ("async_update_container", "update_container", ("c1",)),
        ("async_update_all_containers", "update_all_containers", ()),
        ("async_refresh_docker_digests", "refresh_docker_digests", ()),
        ("async_start_vm", "start_vm", ("vm1",)),
        ("async_stop_vm", "stop_vm", ("vm1",)),
        ("async_force_stop_vm", "force_stop_vm", ("vm1",)),
        ("async_reboot_vm", "reboot_vm", ("vm1",)),
        ("async_pause_vm", "pause_vm", ("vm1",)),
        ("async_resume_vm", "resume_vm", ("vm1",)),
        ("async_reset_vm", "reset_vm", ("vm1",)),
        ("async_archive_all_notifications", "archive_all_notifications", ()),
        ("async_delete_all_notifications", "delete_all_notifications", ()),
    ],
)
async def test_system_action_wrappers(
    hass, mock_api_client, mock_config_entry, wrapper, client_method, args
):
    """Each system action wrapper delegates to the library client."""
    setattr(mock_api_client, client_method, AsyncMock())
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    await getattr(coordinator, wrapper)(*args)

    getattr(mock_api_client, client_method).assert_awaited_once_with(*args)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("wrapper", "client_method", "args", "kwargs"),
    [
        ("async_start_array", "start_array", (), {}),
        ("async_stop_array", "stop_array", (), {}),
        ("async_start_parity_check", "start_parity_check", (), {"correct": True}),
        ("async_cancel_parity_check", "cancel_parity_check", (), {}),
        ("async_pause_parity_check", "pause_parity_check", (), {}),
        ("async_resume_parity_check", "resume_parity_check", (), {}),
        ("async_spin_up_disk", "spin_up_disk", ("disk1",), {}),
        ("async_spin_down_disk", "spin_down_disk", ("disk1",), {}),
    ],
)
async def test_storage_action_wrappers(
    hass, mock_api_client, mock_config_entry, wrapper, client_method, args, kwargs
):
    """Each storage action wrapper delegates to the library client."""
    setattr(mock_api_client, client_method, AsyncMock())
    coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)

    await getattr(coordinator, wrapper)(*args, **kwargs)

    getattr(mock_api_client, client_method).assert_awaited_once_with(*args, **kwargs)


# =============================================================================
# Storage Data Properties / Optional Query Error Branches
# =============================================================================


def test_storage_data_boot_fallback() -> None:
    """Boot falls back to bootDevices[0] and then None."""
    from unraid_api import UnraidArray
    from unraid_api.models import ArrayDisk

    from custom_components.unraid.coordinator import UnraidStorageData

    flash = ArrayDisk(id="flash", name="flash")
    with_devices = UnraidStorageData(
        array=UnraidArray(state="STARTED", bootDevices=[flash])
    )
    assert with_devices.boot is flash

    without_boot = UnraidStorageData(array=UnraidArray(state="STARTED"))
    assert without_boot.boot is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "client_method", "expected"),
    [
        ("_query_optional_docker", "typed_get_containers_safe", None),
        ("_query_optional_vms", "typed_get_vms", None),
        ("_query_optional_ups", "typed_get_ups_devices", None),
        ("_query_optional_mover_status", "typed_get_vars", None),
        ("_query_optional_network_metrics", "get_network_metrics", None),
    ],
)
async def test_system_optional_queries_fail_gracefully(
    hass, mock_api_client, mock_config_entry, method, client_method, expected
):
    """Optional system queries return None on API errors."""
    setattr(
        mock_api_client, client_method, AsyncMock(side_effect=UnraidAPIError("nope"))
    )
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    assert await getattr(coordinator, method)() == expected


@pytest.mark.asyncio
async def test_docker_update_status_auth_failure(
    hass: HomeAssistant, mock_api_client: MagicMock, mock_config_entry: MagicMock
) -> None:
    """Start reauthentication when the status query rejects the credentials."""
    mock_api_client.get_container_update_statuses.side_effect = (
        UnraidAuthenticationError("Invalid API key")
    )
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(ConfigEntryAuthFailed, match="Authentication failed"):
        await coordinator._async_update_data()


async def test_storage_operation_vars_auth_failure(
    hass: HomeAssistant, mock_api_client: MagicMock, mock_config_entry: MagicMock
) -> None:
    """Request reauthentication when the array operation read rejects the API key."""
    mock_api_client.typed_get_vars.side_effect = UnraidAuthenticationError(
        "Invalid API key"
    )
    coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(ConfigEntryAuthFailed, match="Authentication failed"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_system_coordinator_last_known_good_docker_fallback(
    hass, mock_api_client, mock_config_entry
):
    """Docker containers fallback to last known-good cache when optional query fails."""
    container = make_docker_container(name="plex")
    mock_api_client.typed_get_containers_safe = AsyncMock(return_value=[container])
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    # First update succeeds and populates cache
    data = await coordinator._async_update_data()
    assert len(data.containers) == 1
    assert data.containers[0].name == "plex"
    assert coordinator.optional_query_status["containers"] is True

    # Next update has a Docker query error (e.g. HTTP 504 / timeout)
    mock_api_client.typed_get_containers_safe = AsyncMock(
        side_effect=UnraidAPIError("HTTP error 504")
    )
    coordinator._force_docker_refresh = True
    data_after_error = await coordinator._async_update_data()

    # Containers should be preserved from last known-good cache
    assert len(data_after_error.containers) == 1
    assert data_after_error.containers[0].name == "plex"
    assert coordinator.optional_query_status["containers"] is False


@pytest.mark.asyncio
async def test_system_coordinator_last_known_good_vms_ups_network_fallback(
    hass, mock_api_client, mock_config_entry
):
    """Optional resources fall back to last known-good cache on query failure."""
    from unraid_api.models import NetworkMetrics

    vm = make_vm(name="windows11")
    ups = make_ups(name="CyberPower")
    net = NetworkMetrics(name="eth0")

    mock_api_client.typed_get_vms = AsyncMock(return_value=[vm])
    mock_api_client.typed_get_ups_devices = AsyncMock(return_value=[ups])
    mock_api_client.get_network_metrics = AsyncMock(return_value=[net])
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    # First update populates caches
    data = await coordinator._async_update_data()
    assert len(data.vms) == 1
    assert len(data.ups_devices) == 1
    assert len(data.network_metrics) == 1
    assert coordinator.optional_query_status["vms"] is True
    assert coordinator.optional_query_status["ups_devices"] is True
    assert coordinator.optional_query_status["network_metrics"] is True

    # Second update where queries fail
    mock_api_client.typed_get_vms = AsyncMock(side_effect=UnraidTimeoutError("timeout"))
    mock_api_client.typed_get_ups_devices = AsyncMock(
        side_effect=UnraidConnectionError("conn err")
    )
    mock_api_client.get_network_metrics = AsyncMock(
        side_effect=UnraidAPIError("api err")
    )

    data2 = await coordinator._async_update_data()
    assert len(data2.vms) == 1
    assert data2.vms[0].name == "windows11"
    assert len(data2.ups_devices) == 1
    assert data2.ups_devices[0].name == "CyberPower"
    assert len(data2.network_metrics) == 1
    assert data2.network_metrics[0].name == "eth0"
    assert coordinator.optional_query_status["vms"] is False
    assert coordinator.optional_query_status["ups_devices"] is False
    assert coordinator.optional_query_status["network_metrics"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "client_method"),
    [
        ("_query_optional_docker", "typed_get_containers_safe"),
        ("_query_optional_vms", "typed_get_vms"),
        ("_query_optional_ups", "typed_get_ups_devices"),
        ("_query_optional_mover_status", "typed_get_vars"),
        ("_query_optional_network_metrics", "get_network_metrics"),
    ],
)
async def test_system_optional_queries_raise_auth_errors(
    hass, mock_api_client, mock_config_entry, method, client_method
):
    """Auth failures always propagate from optional queries."""
    setattr(
        mock_api_client,
        client_method,
        AsyncMock(side_effect=UnraidAuthenticationError("denied")),
    )
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UnraidAuthenticationError):
        await getattr(coordinator, method)()


@pytest.mark.asyncio
async def test_request_docker_refresh_forces_fetch(
    hass, mock_api_client, mock_config_entry
):
    """async_request_docker_refresh sets the force flag and requests refresh."""
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)
    coordinator.async_request_refresh = AsyncMock()

    await coordinator.async_request_docker_refresh()

    assert coordinator._force_docker_refresh is True
    coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_system_update_runtime_error_raises_update_failed(
    hass, mock_api_client, mock_config_entry
):
    """RuntimeError (session closed during shutdown) maps to UpdateFailed."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    mock_api_client.get_system_metrics_safe = AsyncMock(
        side_effect=RuntimeError("Session is closed")
    )
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_storage_optional_shares_auth_error_raises(
    hass, mock_api_client, mock_config_entry
):
    """Auth errors propagate from the optional shares query."""
    mock_api_client.typed_get_shares = AsyncMock(
        side_effect=UnraidAuthenticationError("denied")
    )
    coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_shares()


# =============================================================================
# Infra Coordinator Optional Queries / Error Paths
# =============================================================================


def _infra_coordinator(
    hass, mock_api_client, mock_config_entry
) -> UnraidInfraCoordinator:
    """Build an infra coordinator for tests."""
    return UnraidInfraCoordinator(
        hass=hass,
        api_client=mock_api_client,
        server_name="tower",
        config_entry=mock_config_entry,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "client_method", "empty"),
    [
        ("_query_optional_services", "typed_get_services", []),
        ("_query_optional_registration", "typed_get_registration", None),
        ("_query_optional_cloud", "typed_get_cloud", None),
        ("_query_optional_connect", "typed_get_connect", None),
        ("_query_optional_remote_access", "typed_get_remote_access", None),
        ("_query_optional_vars", "typed_get_vars", None),
        ("_query_optional_network", "typed_get_network", None),
    ],
)
async def test_infra_optional_queries_fail_gracefully(
    hass, mock_api_client, mock_config_entry, method, client_method, empty
):
    """Optional infra queries return empty results on API errors."""
    setattr(
        mock_api_client, client_method, AsyncMock(side_effect=UnraidAPIError("nope"))
    )
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    assert await getattr(coordinator, method)() == empty


@pytest.mark.asyncio
async def test_infra_installed_plugins_failure_returns_empty(
    hass, mock_api_client, mock_config_entry
):
    """Installed plugins query swallows all errors."""
    mock_api_client.query = AsyncMock(side_effect=RuntimeError("boom"))
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    assert await coordinator._query_installed_plugins() == []


@pytest.mark.asyncio
async def test_infra_update_auth_error_raises_config_entry_auth_failed(
    hass, mock_api_client, mock_config_entry
):
    """Auth errors during infra update raise ConfigEntryAuthFailed."""
    from homeassistant.exceptions import ConfigEntryAuthFailed

    mock_api_client.typed_get_services = AsyncMock(
        side_effect=UnraidAuthenticationError("denied")
    )
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


def test_storage_data_capacity_and_parity_properties() -> None:
    """parity_status and explicit boot are exposed via properties."""
    from unraid_api import UnraidArray
    from unraid_api.models import ArrayDisk, ParityCheck

    from custom_components.unraid.coordinator import UnraidStorageData

    flash = ArrayDisk(id="flash", name="flash")
    parity = ParityCheck(status="COMPLETED")
    data = UnraidStorageData(
        array=UnraidArray(state="STARTED", parityCheckStatus=parity, boot=flash)
    )
    assert data.parity_status is parity
    assert data.boot is flash


@pytest.mark.asyncio
async def test_system_update_tolerates_notification_processing_api_error(
    hass, mock_api_client, mock_config_entry
):
    """API errors during notification event processing don't fail the update."""
    mock_api_client.typed_get_notifications = AsyncMock(
        side_effect=UnraidAPIError("boom")
    )
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    data = await coordinator._async_update_data()

    assert data is not None


@pytest.mark.asyncio
async def test_system_update_tolerates_notification_processing_crash(
    hass, mock_api_client, mock_config_entry
):
    """Unexpected notification processing errors don't fail the update."""
    mock_api_client.typed_get_notifications = AsyncMock(side_effect=RuntimeError("bug"))
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    data = await coordinator._async_update_data()

    assert data is not None


@pytest.mark.asyncio
async def test_storage_parity_history_auth_error_raises(
    hass, mock_api_client, mock_config_entry
):
    """Auth errors propagate from the parity history query."""
    mock_api_client.get_parity_history = AsyncMock(
        side_effect=UnraidAuthenticationError("denied")
    )
    coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UnraidAuthenticationError):
        await coordinator._query_optional_parity_history()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client_method",
    [
        "typed_get_services",
        "typed_get_registration",
        "typed_get_cloud",
        "typed_get_connect",
        "typed_get_remote_access",
        "typed_get_vars",
        "typed_get_network",
        "get_installed_unraid_plugins",
    ],
)
async def test_infra_optional_queries_raise_auth_errors(
    hass, mock_api_client, mock_config_entry, client_method
):
    """Auth failures always propagate from infra optional queries."""
    method_map = {
        "typed_get_services": "_query_optional_services",
        "typed_get_registration": "_query_optional_registration",
        "typed_get_cloud": "_query_optional_cloud",
        "typed_get_connect": "_query_optional_connect",
        "typed_get_remote_access": "_query_optional_remote_access",
        "typed_get_vars": "_query_optional_vars",
        "typed_get_network": "_query_optional_network",
        "get_installed_unraid_plugins": "_query_installed_plugins",
    }
    setattr(
        mock_api_client,
        client_method,
        AsyncMock(side_effect=UnraidAuthenticationError("denied")),
    )
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UnraidAuthenticationError):
        await getattr(coordinator, method_map[client_method])()


@pytest.mark.asyncio
async def test_infra_installed_plugins_api_error_returns_empty(
    hass, mock_api_client, mock_config_entry
):
    """Unraid API errors in the plugins query return an empty list."""
    mock_api_client.get_installed_unraid_plugins = AsyncMock(
        side_effect=UnraidAPIError("nope")
    )
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    assert await coordinator._query_installed_plugins() == []


@pytest.mark.asyncio
async def test_infra_installed_plugins_payload_shapes(
    hass, mock_api_client, mock_config_entry
):
    """Plugins query handles list payloads with None and bad shapes."""
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    mock_api_client.get_installed_unraid_plugins = AsyncMock(
        return_value=["a", None, "b"]
    )
    assert await coordinator._query_installed_plugins() == ["a", "b"]

    mock_api_client.get_installed_unraid_plugins = AsyncMock(return_value="bad")
    assert await coordinator._query_installed_plugins() == []

    mock_api_client.get_installed_unraid_plugins = AsyncMock(return_value=12345)
    assert await coordinator._query_installed_plugins() == []


@pytest.mark.asyncio
async def test_infra_update_connection_error_raises_update_failed(
    hass, mock_api_client, mock_config_entry
):
    """Runtime errors (session closed) during infra update raise UpdateFailed."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    mock_api_client.typed_get_services = AsyncMock(
        side_effect=RuntimeError("Session is closed")
    )
    coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


# =============================================================================
# New 1.13.0 API Method Tests
# =============================================================================


@pytest.mark.asyncio
async def test_system_coordinator_update_container_autostart(
    hass, mock_api_client, mock_config_entry
):
    """Test updating container autostart mutation and refresh triggers."""
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)
    coordinator.async_request_docker_refresh = AsyncMock()

    await coordinator.async_update_container_autostart("c1", auto_start=True)
    mock_api_client.update_container_autostart.assert_called_once_with(
        [{"id": "c1", "autoStart": True}]
    )
    coordinator.async_request_docker_refresh.assert_called_once()


@pytest.mark.asyncio
async def test_system_coordinator_recalculate_notifications(
    hass, mock_api_client, mock_config_entry
):
    """Test recalculate notification overview mutation and refresh triggers."""
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)
    coordinator.async_request_refresh = AsyncMock()

    await coordinator.async_recalculate_notifications()
    mock_api_client.recalculate_notification_overview.assert_called_once()
    coordinator.async_request_refresh.assert_called_once()


@pytest.mark.asyncio
async def test_storage_coordinator_clear_disk_statistics(
    hass, mock_api_client, mock_config_entry
):
    """Test clear disk statistics mutation and refresh triggers."""
    coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)
    coordinator.async_request_refresh = AsyncMock()

    await coordinator.async_clear_disk_statistics("disk1")
    mock_api_client.clear_array_disk_statistics.assert_called_once_with("disk1")
    coordinator.async_request_refresh.assert_called_once()


@pytest.mark.asyncio
async def test_system_coordinator_query_optional_network_interfaces(
    hass, mock_api_client, mock_config_entry
):
    """Test optional network interfaces query with caching."""
    from unraid_api.exceptions import UnraidAPIError
    from unraid_api.models import InfoNetworkInterface

    iface = InfoNetworkInterface(id="eth0", name="eth0", speed=1000)
    mock_api_client.typed_get_network_interfaces = AsyncMock(return_value=[iface])
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    # Direct query succeeds
    result = await coordinator._query_optional_network_interfaces()
    assert result == [iface]

    # Optional system data fetch updates cache
    (
        _,
        _,
        _,
        _,
        _,
        ifaces,
        _,
    ) = await coordinator._async_fetch_optional_system_data()
    assert ifaces == [iface]
    assert coordinator._cached_network_interfaces == [iface]

    # Subsequent error falls back to cache
    mock_api_client.typed_get_network_interfaces = AsyncMock(
        side_effect=UnraidAPIError("API failure")
    )
    (
        _,
        _,
        _,
        _,
        _,
        fallback_ifaces,
        _,
    ) = await coordinator._async_fetch_optional_system_data()
    assert fallback_ifaces == [iface]


@pytest.mark.asyncio
async def test_system_coordinator_query_optional_plugin_operations(
    hass, mock_api_client, mock_config_entry
):
    """Test optional plugin operations query in system coordinator."""
    from unraid_api.models import PluginInstallOperation

    op = PluginInstallOperation(id="op1", name="test.plg", status="RUNNING")
    mock_api_client.get_plugin_install_operations = AsyncMock(return_value=[op])
    coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)

    result = await coordinator._query_optional_plugin_operations()
    assert result == [op]

    # Error handling returns None on failure
    mock_api_client.get_plugin_install_operations = AsyncMock(
        side_effect=Exception("API error")
    )
    fallback = await coordinator._query_optional_plugin_operations()
    assert fallback is None


@pytest.mark.parametrize(
    ("api_version", "full"),
    [
        ("4.37.6", True),
        ("4.38.0", True),
        ("4.37.6+local", True),
        ("4.37.5", False),
        ("4.31.1", False),
        (None, False),
        ("", False),
        ("invalid", False),
        ("4.37.6rc1", False),
    ],
)
async def test_temperature_metrics_selection(
    hass, mock_api_client, mock_config_entry, api_version, full
):
    """Select the metrics query once from cached setup info without extra I/O."""
    coordinator = UnraidSystemCoordinator(
        hass,
        mock_api_client,
        "tower",
        mock_config_entry,
        make_server_info(api_version=api_version),
    )
    data = await coordinator._async_update_data()
    selected = (
        mock_api_client.get_system_metrics
        if full
        else mock_api_client.get_system_metrics_safe
    )
    unused = (
        mock_api_client.get_system_metrics_safe
        if full
        else mock_api_client.get_system_metrics
    )
    selected.assert_awaited_once_with()
    unused.assert_not_awaited()
    mock_api_client.get_server_info.assert_not_awaited()
    mock_api_client.get_version.assert_not_called()
    mock_api_client.supports_standby_safe_temperature_metrics.assert_not_called()
    assert data.metrics is selected.return_value
    assert coordinator.update_interval == timedelta(seconds=30)


@pytest.mark.parametrize("api_version", ["4.37.6", "4.31.1"])
@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (UnraidAuthenticationError("auth"), ConfigEntryAuthFailed),
        (UnraidConnectionError("connection"), UpdateFailed),
        (UnraidTimeoutError("timeout"), UpdateFailed),
        (UnraidAPIError("api"), UpdateFailed),
        (RuntimeError("runtime"), UpdateFailed),
    ],
)
async def test_temperature_metrics_errors(
    hass, mock_api_client, mock_config_entry, api_version, error, expected
):
    """Both query modes preserve required-call errors without retrying another mode."""
    coordinator = UnraidSystemCoordinator(
        hass,
        mock_api_client,
        "tower",
        mock_config_entry,
        make_server_info(api_version=api_version),
    )
    full = api_version == "4.37.6"
    selected = (
        mock_api_client.get_system_metrics
        if full
        else mock_api_client.get_system_metrics_safe
    )
    unused = (
        mock_api_client.get_system_metrics_safe
        if full
        else mock_api_client.get_system_metrics
    )
    selected.side_effect = error
    with pytest.raises(expected):
        await coordinator._async_update_data()
    selected.assert_awaited_once_with()
    unused.assert_not_awaited()
    mock_api_client.typed_get_vms.assert_not_awaited()


class _UnreachableError(UpdateFailed):
    """Sentinel UpdateFailedUnreachable subclass for coordinator routing tests."""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        UnraidConnectionError("connection"),
        UnraidTimeoutError("timeout"),
        RuntimeError("session closed"),
    ],
)
@pytest.mark.parametrize("kind", ["system", "storage", "infra"])
async def test_coordinators_raise_update_failed_unreachable_on_outage(
    hass: HomeAssistant,
    mock_api_client: MagicMock,
    mock_config_entry: MagicMock,
    kind: str,
    error: Exception,
) -> None:
    """Route connection, timeout, and runtime errors through UpdateFailedUnreachable."""
    if kind == "system":
        coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)
        target: Any = mock_api_client.get_system_metrics_safe
    elif kind == "storage":
        coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)
        target = mock_api_client.typed_get_array
    else:
        coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)
        target = None

    with patch(
        "custom_components.unraid.coordinator.UpdateFailedUnreachable",
        _UnreachableError,
    ):
        if kind == "infra":
            with (
                patch.object(
                    coordinator, "_query_optional_services", side_effect=error
                ),
                pytest.raises(_UnreachableError, match="Connection error"),
            ):
                await coordinator._async_update_data()
        else:
            target.side_effect = error
            with pytest.raises(_UnreachableError, match="Connection error"):
                await coordinator._async_update_data()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["system", "storage", "infra"])
async def test_coordinators_raise_plain_update_failed_on_api_error(
    hass: HomeAssistant,
    mock_api_client: MagicMock,
    mock_config_entry: MagicMock,
    kind: str,
) -> None:
    """Keep UnraidAPIError mapped to UpdateFailed, not UpdateFailedUnreachable."""
    error = UnraidAPIError("api failure")
    if kind == "system":
        coordinator = _system_coordinator(hass, mock_api_client, mock_config_entry)
        mock_api_client.get_system_metrics_safe.side_effect = error
    elif kind == "storage":
        coordinator = _storage_coordinator(hass, mock_api_client, mock_config_entry)
        mock_api_client.typed_get_array.side_effect = error
    else:
        coordinator = _infra_coordinator(hass, mock_api_client, mock_config_entry)

    with patch(
        "custom_components.unraid.coordinator.UpdateFailedUnreachable",
        _UnreachableError,
    ):
        if kind == "infra":
            with (
                patch.object(
                    coordinator, "_query_optional_services", side_effect=error
                ),
                pytest.raises(UpdateFailed, match="API error") as exc_info,
            ):
                await coordinator._async_update_data()
        else:
            with pytest.raises(UpdateFailed, match="API error") as exc_info:
                await coordinator._async_update_data()

    assert not isinstance(exc_info.value, _UnreachableError)
