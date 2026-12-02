"""Tests for base entity classes."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.helpers import entity as entity_helper
from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.unraid import (
    binary_sensor,
    button,
    entity,
    event,
    sensor,
    switch,
    update,
)
from custom_components.unraid.const import DOMAIN
from custom_components.unraid.coordinator import (
    UnraidStorageCoordinator,
    UnraidSystemCoordinator,
)
from custom_components.unraid.entity import (
    UnraidBaseEntity,
    UnraidEntity,
    UnraidEntityDescription,
    async_delegate_entity_id_changed,
)
from custom_components.unraid.event import UnraidNotificationsEventEntity
from custom_components.unraid.sensor import UPSEnergySensor
from tests.conftest import make_storage_data, make_system_data

# =============================================================================
# UnraidEntityDescription Tests
# =============================================================================


def test_entity_description_defaults() -> None:
    """Test entity description has sensible defaults."""
    description = UnraidEntityDescription(
        key="test_entity",
    )

    assert description.key == "test_entity"
    # Default functions should return True
    assert description.available_fn(None) is True
    assert description.supported_fn(None) is True


def test_entity_description_custom_available_fn() -> None:
    """Test entity description with custom available function."""

    # Custom function that checks for specific data
    def custom_available(data) -> bool:
        if data is None:
            return False
        return hasattr(data, "metrics") and data.metrics is not None

    description = UnraidEntityDescription(
        key="test_entity",
        available_fn=custom_available,
    )

    # Test with None data
    assert description.available_fn(None) is False

    # Test with valid data
    data = make_system_data(cpu_percent=50.0)
    assert description.available_fn(data) is True


def test_entity_description_custom_supported_fn() -> None:
    """Test entity description with custom supported function."""

    # Custom function that checks for UPS support
    def ups_supported(data) -> bool:
        return data is not None and len(data.ups_devices) > 0

    description = UnraidEntityDescription(
        key="ups_sensor",
        supported_fn=ups_supported,
    )

    # Test with no UPS devices
    data = make_system_data()
    assert description.supported_fn(data) is False


# =============================================================================
# UnraidBaseEntity Tests
# =============================================================================


def test_base_entity_creation() -> None:
    """Test base entity creation with all parameters."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True

    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="test-uuid-123",
        server_name="tower",
        resource_id="cpu_usage",
        name="CPU Usage",
        server_info={
            "manufacturer": "Lime Technology",
            "model": "Unraid 7.2.0",
            "serial_number": "ABC123",
            "sw_version": "7.2.4",
            "hw_version": "1.0",
            "configuration_url": "https://tower.local",
        },
    )

    assert entity.unique_id == "test-uuid-123_cpu_usage"
    assert entity.name == "CPU Usage"
    assert entity._attr_has_entity_name is True

    # Check device info
    assert entity.device_info == DeviceInfo(
        identifiers={(DOMAIN, "test-uuid-123")},
        name="tower",
        manufacturer="Lime Technology",
        model="Unraid 7.2.0",
        serial_number="ABC123",
        sw_version="7.2.4",
        hw_version="1.0",
        configuration_url="https://tower.local",
    )


def test_base_entity_creation_without_server_info() -> None:
    """Test base entity creation without server_info."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True

    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="test-uuid",
        server_name="tower",
        resource_id="sensor",
        name="Test Sensor",
        server_info=None,
    )

    # Device info should have None for optional fields
    assert entity.device_info == DeviceInfo(
        identifiers={(DOMAIN, "test-uuid")},
        name="tower",
        manufacturer=None,
        model=None,
        serial_number=None,
        sw_version=None,
        hw_version=None,
        configuration_url=None,
    )


def test_base_entity_availability_success() -> None:
    """Test entity availability when coordinator update succeeds."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True

    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="test-uuid",
        server_name="tower",
        resource_id="sensor",
        name="Test",
    )

    assert entity.available is True


def test_base_entity_availability_failure() -> None:
    """Test entity availability when coordinator update fails."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = False

    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="test-uuid",
        server_name="tower",
        resource_id="sensor",
        name="Test",
    )

    assert entity.available is False


# =============================================================================
# UnraidEntity Tests (with EntityDescription)
# =============================================================================


def test_unraid_entity_creation() -> None:
    """Test UnraidEntity creation with description."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True
    coordinator.data = make_system_data(cpu_percent=50.0)

    description = UnraidEntityDescription(
        key="cpu_usage",
        name="CPU Usage",
    )

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
    )

    assert entity.unique_id == "test-uuid_cpu_usage"
    assert entity.name == "CPU Usage"
    assert entity.entity_description == description


def test_unraid_entity_uses_key_as_name_fallback() -> None:
    """Test UnraidEntity correctly handles description.name being UNDEFINED."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True
    coordinator.data = make_system_data()

    # When name is explicitly set to None, it falls back to key
    description = UnraidEntityDescription(
        key="some_sensor_key",
        name=None,  # Explicitly set to None to test fallback
    )

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
    )

    # When name is None, the code falls back to using the key
    assert entity._attr_name == "some_sensor_key"


def test_unraid_entity_availability_with_custom_fn() -> None:
    """Test UnraidEntity availability with custom available_fn."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True
    coordinator.data = make_system_data(cpu_percent=50.0)

    # Custom available function that checks for metrics
    def check_metrics(data) -> bool:
        return data is not None and data.metrics is not None

    description = UnraidEntityDescription(
        key="cpu_usage",
        available_fn=check_metrics,
    )

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
    )

    # Should be available
    assert entity.available is True

    # Make data None - should be unavailable
    coordinator.data = None
    assert entity.available is False


def test_unraid_entity_unavailable_when_coordinator_fails() -> None:
    """Test UnraidEntity unavailable when coordinator update fails."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = False  # Coordinator failed
    coordinator.data = make_system_data()

    description = UnraidEntityDescription(key="test")

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
    )

    # Should be unavailable because coordinator failed
    assert entity.available is False


def test_unraid_entity_unavailable_when_data_none() -> None:
    """Test UnraidEntity unavailable when coordinator data is None."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True
    coordinator.data = None  # No data

    description = UnraidEntityDescription(key="test")

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
    )

    # Should be unavailable because data is None
    assert entity.available is False


def test_unraid_entity_with_server_info() -> None:
    """Test UnraidEntity with server_info passed through."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True
    coordinator.data = make_system_data()

    description = UnraidEntityDescription(key="test")

    server_info = {
        "manufacturer": "Test Manufacturer",
        "model": "Test Model",
    }

    entity = UnraidEntity(
        coordinator=coordinator,
        entity_description=description,
        server_uuid="test-uuid",
        server_name="tower",
        server_info=server_info,
    )

    assert entity.device_info == DeviceInfo(
        identifiers={(DOMAIN, "test-uuid")},
        name="tower",
        manufacturer="Test Manufacturer",
        model="Test Model",
        serial_number=None,
        sw_version=None,
        hw_version=None,
        configuration_url=None,
    )


# =============================================================================
# Edge Cases
# =============================================================================


def test_entity_with_storage_coordinator() -> None:
    """Test entity works with storage coordinator."""
    coordinator = MagicMock(spec=UnraidStorageCoordinator)
    coordinator.last_update_success = True
    coordinator.data = make_storage_data(array_state="STARTED")

    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="test-uuid",
        server_name="tower",
        resource_id="array_state",
        name="Array State",
    )

    assert entity.available is True
    assert entity.unique_id == "test-uuid_array_state"


def test_entity_description_available_fn_with_storage_data() -> None:
    """Test entity description available_fn with storage data."""

    def array_started(data) -> bool:
        if data is None or data.array is None:
            return False
        return data.array.state == "STARTED"

    description = UnraidEntityDescription(
        key="array_sensor",
        available_fn=array_started,
    )

    # Test with started array
    data = make_storage_data(array_state="STARTED")
    assert description.available_fn(data) is True

    # Test with stopped array
    data = make_storage_data(array_state="STOPPED")
    assert description.available_fn(data) is False


def test_entity_unique_id_special_characters() -> None:
    """Test entity unique_id handles special characters in resource_id."""
    coordinator = MagicMock(spec=UnraidSystemCoordinator)
    coordinator.last_update_success = True

    # Resource ID with underscores and numbers
    entity = UnraidBaseEntity(
        coordinator=coordinator,
        server_uuid="uuid-123-abc",
        server_name="tower",
        resource_id="disk_1_temperature",
        name="Disk 1 Temperature",
    )

    assert entity.unique_id == "uuid-123-abc_disk_1_temperature"


def test_entity_description_supported_fn_filters_entities() -> None:
    """Test supported_fn can be used to filter entities during setup."""
    # This tests the pattern used in async_setup_entry

    def has_ups(data) -> bool:
        """Check if UPS devices are available."""
        return data is not None and len(data.ups_devices) > 0

    description = UnraidEntityDescription(
        key="ups_battery",
        supported_fn=has_ups,
    )

    # Without UPS devices - should not be supported
    data = make_system_data()
    assert description.supported_fn(data) is False

    # With UPS devices - should be supported
    from unraid_api.models import UPSBattery, UPSDevice

    ups = UPSDevice(
        id="ups:1",
        name="APC UPS",
        status="Online",
        battery=UPSBattery(chargeLevel=100, estimatedRuntime=3600),
    )
    data = make_system_data(ups_devices=[ups])
    assert description.supported_fn(data) is True


# =============================================================================
# Dynamic resource entity addition
# =============================================================================


def _make_listener_coordinator() -> tuple[MagicMock, list[Callable[[], None]]]:
    """Create a coordinator mock that records registered listeners."""
    coordinator = MagicMock()
    listeners: list[Callable[[], None]] = []

    def add_listener(callback: Callable[[], None]) -> Callable[[], None]:
        listeners.append(callback)
        return lambda: listeners.remove(callback)

    coordinator.async_add_listener = add_listener
    return coordinator, listeners


def test_dynamic_entities_created_for_existing_resources() -> None:
    """Resources present at setup get entities immediately."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    added: list = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: [{"name": "plex"}, {"name": "sonarr"}],
        get_key=lambda r: r["name"],
        create_entities=lambda r: [f"entity_{r['name']}"],
    )

    assert added == ["entity_plex", "entity_sonarr"]
    assert len(listeners) == 1


def test_dynamic_entities_added_for_new_resources_on_refresh() -> None:
    """Resources appearing after setup get entities via the listener."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list = [{"name": "plex"}]
    added: list = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=lambda r: [f"entity_{r['name']}"],
    )
    assert added == ["entity_plex"]

    # New container appears — next coordinator refresh adds its entities
    resources.append({"name": "jellyfin"})
    listeners[0]()
    assert added == ["entity_plex", "entity_jellyfin"]

    # Repeated refreshes never duplicate entities
    listeners[0]()
    assert added == ["entity_plex", "entity_jellyfin"]


def test_dynamic_entities_unsubscribe() -> None:
    """The returned callable removes the coordinator listener."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()

    remove = async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=lambda _: None,
        get_resources=list,
        get_key=str,
        create_entities=lambda r: [r],
    )
    assert len(listeners) == 1
    remove()
    assert listeners == []


class _FakeDynamicEntity:
    """Minimal fake entity supporting unique_id and async_on_remove."""

    def __init__(
        self,
        unique_id: str | None,
        *,
        registry_entry: object | None = None,
    ) -> None:
        self.unique_id = unique_id
        self.registry_entry = registry_entry
        self._on_remove: list[Callable[[], None]] = []

    def async_on_remove(self, callback: Callable[[], None]) -> None:
        self._on_remove.append(callback)

    def remove(self) -> None:
        callbacks = list(self._on_remove)
        self._on_remove.clear()
        for callback in callbacks:
            callback()


def test_dynamic_entities_recreated_after_removal_and_return() -> None:
    """Removed resource entities are recreated when the resource returns."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list[dict[str, str]] = [{"name": "eth0"}]
    added: list[_FakeDynamicEntity] = []
    created_count = 0

    def create_entities(res: dict[str, str]) -> list[_FakeDynamicEntity]:
        nonlocal created_count
        created_count += 1
        return [_FakeDynamicEntity(f"uid_{res['name']}")]

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=create_entities,
    )
    assert len(added) == 1
    first = added[0]

    # Resource disappears and its entity is removed from Home Assistant.
    resources.clear()
    first.remove()
    listeners[0]()
    assert len(added) == 1

    # Resource returns -> recreated on next refresh.
    resources.append({"name": "eth0"})
    listeners[0]()
    assert len(added) == 2
    assert added[1] is not first
    assert created_count == 2


def test_dynamic_entities_retained_on_transient_absence_without_removal() -> None:
    """Transiently absent resources are not re-added if still registered."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list[dict[str, str]] = [{"name": "eth0"}]
    added: list[_FakeDynamicEntity] = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=lambda r: [_FakeDynamicEntity(f"uid_{r['name']}")],
    )
    assert len(added) == 1

    # Resource disappears briefly without entity removal, then returns.
    resources.clear()
    listeners[0]()
    resources.append({"name": "eth0"})
    listeners[0]()
    assert len(added) == 1


def test_dynamic_entities_multi_entity_partial_and_full_removal() -> None:
    """Partial removal recreates only missing entities; full removal recreates all."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list[dict[str, str]] = [{"name": "eth0"}]
    added: list[_FakeDynamicEntity] = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=lambda r: [
            _FakeDynamicEntity(f"uid_{r['name']}_rx"),
            _FakeDynamicEntity(f"uid_{r['name']}_tx"),
        ],
    )
    assert [e.unique_id for e in added] == ["uid_eth0_rx", "uid_eth0_tx"]
    rx_v1, tx_v1 = added

    # Remove only rx; tx remains active.
    rx_v1.remove()
    listeners[0]()
    assert [e.unique_id for e in added] == [
        "uid_eth0_rx",
        "uid_eth0_tx",
        "uid_eth0_rx",
    ]
    rx_v2 = added[2]
    assert rx_v2 is not rx_v1

    # Subsequent refresh does not re-add either entity.
    listeners[0]()
    assert len(added) == 3

    # Remove both, resource disappears, then returns -> both recreated.
    rx_v2.remove()
    tx_v1.remove()
    resources.clear()
    listeners[0]()
    assert len(added) == 3

    resources.append({"name": "eth0"})
    listeners[0]()
    assert [e.unique_id for e in added[3:]] == ["uid_eth0_rx", "uid_eth0_tx"]


def test_dynamic_entities_stale_remove_callback_does_not_forget_replacement() -> None:
    """A duplicate remove callback on an old entity cannot drop its replacement."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list[dict[str, str]] = [{"name": "eth0"}]
    added: list[_FakeDynamicEntity] = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=lambda r: [_FakeDynamicEntity(f"uid_{r['name']}")],
    )
    first = added[0]
    stale_callbacks = list(first._on_remove)
    first.remove()

    listeners[0]()
    assert len(added) == 2

    # Replay the stale callback from the first entity after replacement exists.
    for cb in stale_callbacks:
        cb()

    listeners[0]()
    assert len(added) == 2


def test_dynamic_entities_duplicate_keys_and_add_failure_rollback() -> None:
    """Duplicate keys in one poll add once; add failures roll back cleanly."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    resources: list[dict[str, str]] = [{"name": "eth0"}, {"name": "eth0"}]
    added: list[_FakeDynamicEntity] = []
    should_fail = True

    def add_entities(entities: list[_FakeDynamicEntity]) -> None:
        if should_fail:
            raise RuntimeError("transient add failure")
        added.extend(entities)

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=add_entities,
        get_resources=lambda: resources,
        get_key=lambda r: r["name"],
        create_entities=lambda r: [_FakeDynamicEntity(f"uid_{r['name']}")],
    )
    assert added == []

    # Next refresh succeeds and adds the entity once despite duplicate key.
    should_fail = False
    listeners[0]()
    assert [e.unique_id for e in added] == ["uid_eth0"]


def test_dynamic_entities_without_unique_id_fallback() -> None:
    """Entities lacking unique_id still support partial/full removal."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    added: list[_FakeDynamicEntity] = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: [{"name": "eth0"}],
        get_key=lambda r: r["name"],
        create_entities=lambda _: [_FakeDynamicEntity(None), _FakeDynamicEntity(None)],
    )
    assert len(added) == 2
    first, _second = added

    first.remove()
    listeners[0]()
    assert len(added) == 3

    added[1].remove()
    added[2].remove()
    listeners[0]()
    assert len(added) == 5


def test_dynamic_entities_empty_creation_and_partial_rollback() -> None:
    """Empty create_entities results and partial rediscovery failures stay safe."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    create_empty = True
    should_fail = False
    added: list[_FakeDynamicEntity] = []

    def create_entities(res: dict[str, str]) -> list[_FakeDynamicEntity]:
        if create_empty:
            return []
        return [
            _FakeDynamicEntity(f"uid_{res['name']}_rx"),
            _FakeDynamicEntity(f"uid_{res['name']}_tx"),
        ]

    def add_entities(entities: list[_FakeDynamicEntity]) -> None:
        if should_fail:
            raise RuntimeError("partial rediscovery add failed")
        added.extend(entities)

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=add_entities,
        get_resources=lambda: [{"name": "eth0"}],
        get_key=lambda r: r["name"],
        create_entities=create_entities,
    )
    assert added == []

    # Returning entities later succeeds once create_entities produces them.
    create_empty = False
    listeners[0]()
    assert [e.unique_id for e in added] == ["uid_eth0_rx", "uid_eth0_tx"]

    # Partial removal followed by a failed async_add_entities restores rediscover.
    added[0].remove()
    should_fail = True
    listeners[0]()
    assert len(added) == 2

    should_fail = False
    listeners[0]()
    assert [e.unique_id for e in added] == [
        "uid_eth0_rx",
        "uid_eth0_tx",
        "uid_eth0_rx",
    ]


def test_dynamic_entities_disabled_entity_does_not_loop() -> None:
    """Disabled entities aborted on add must not trigger re-add loops."""
    from custom_components.unraid.entity import async_add_dynamic_resource_entities

    coordinator, listeners = _make_listener_coordinator()
    reg_entry = MagicMock(
        disabled=True, domain="button", platform="unraid", unique_id="uid_disk1"
    )
    added: list[_FakeDynamicEntity] = []

    async_add_dynamic_resource_entities(
        coordinator=coordinator,
        async_add_entities=added.extend,
        get_resources=lambda: [{"id": "disk1"}],
        get_key=lambda r: r["id"],
        create_entities=lambda r: [
            _FakeDynamicEntity(f"uid_{r['id']}", registry_entry=reg_entry)
        ],
    )
    assert len(added) == 1

    # Simulate HA's add_to_platform_abort calling async_on_remove callbacks.
    added[0].remove()
    listeners[0]()
    assert len(added) == 1


def _setup_unraid_entry(hass: object) -> AbstractAsyncContextManager[object]:
    """Create and patch an Unraid MockConfigEntry for full-integration tests."""
    from unittest.mock import AsyncMock

    from homeassistant.const import CONF_API_KEY, CONF_HOST, CONF_PORT, CONF_SSL
    from pytest_homeassistant.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        unique_id="test-uuid-123",
        data={
            CONF_HOST: "192.168.1.100",
            CONF_API_KEY: "test-api-key",
            CONF_PORT: 443,
            CONF_SSL: True,
        },
    )
    entry.add_to_hass(hass)  # type: ignore[arg-type]

    @asynccontextmanager
    async def _run() -> AsyncIterator[MockConfigEntry]:
        ws_instance = MagicMock()
        ws_instance.async_start = AsyncMock()
        ws_instance.async_stop = AsyncMock()
        with (
            patch("custom_components.unraid.async_register_frontend"),
            patch(
                "custom_components.unraid.UnraidWebSocketManager",
                return_value=ws_instance,
            ),
        ):
            assert await hass.config_entries.async_setup(entry.entry_id)  # type: ignore[attr-defined]
            await hass.async_block_till_done()  # type: ignore[attr-defined]
            try:
                yield entry
            finally:
                assert await hass.config_entries.async_unload(entry.entry_id)  # type: ignore[attr-defined]

    return _run()


async def test_dynamic_network_entities_recreated_after_cleanup_and_return(
    hass, mock_unraid_client
) -> None:
    """Removed dynamic entities recreate on resource return without reload."""
    from homeassistant.helpers import entity_registry as er
    from unraid_api.models import NetworkMetrics

    mock_unraid_client.get_network_metrics.return_value = [
        NetworkMetrics(id="eth0", name="eth0", rxSec=125.0, txSec=64.0)
    ]

    async with _setup_unraid_entry(hass) as entry:
        runtime = entry.runtime_data
        uuid = runtime.server_info["uuid"]
        registry = er.async_get(hass)

        def rx_entity_id() -> str | None:
            return registry.async_get_entity_id(
                "sensor", DOMAIN, f"{uuid}_network_eth0_rx"
            )

        def tx_entity_id() -> str | None:
            return registry.async_get_entity_id(
                "sensor", DOMAIN, f"{uuid}_network_eth0_tx"
            )

        assert rx_entity_id() is not None
        assert tx_entity_id() is not None

        # Interface disappears for 3 refreshes so cleanup removes both entities.
        mock_unraid_client.get_network_metrics.return_value = []
        for _ in range(3):
            await runtime.system_coordinator.async_refresh()
            await hass.async_block_till_done()

        assert rx_entity_id() is None
        assert tx_entity_id() is None

        # Interface returns -> entities recreate on the next refresh without reload.
        mock_unraid_client.get_network_metrics.return_value = [
            NetworkMetrics(id="eth0", name="eth0", rxSec=250.0, txSec=128.0)
        ]
        await runtime.system_coordinator.async_refresh()
        await hass.async_block_till_done()

        recreated_rx = rx_entity_id()
        recreated_tx = tx_entity_id()
        assert recreated_rx is not None
        assert recreated_tx is not None
        assert hass.states.get(recreated_rx) is not None
        assert hass.states.get(recreated_tx) is not None

        # Partial removal: delete only rx from the registry; next refresh restores rx.
        registry.async_remove(recreated_rx)
        await hass.async_block_till_done()
        assert rx_entity_id() is None
        assert tx_entity_id() == recreated_tx

        await runtime.system_coordinator.async_refresh()
        await hass.async_block_till_done()
        assert rx_entity_id() is not None
        assert tx_entity_id() == recreated_tx


async def test_dynamic_disabled_entity_recreates_after_registry_delete(
    hass, mock_unraid_client, caplog: pytest.LogCaptureFixture
) -> None:
    """Disabled dynamic entities stay inert until deleted from the registry."""
    from homeassistant.helpers import entity_registry as er
    from unraid_api.models import ArrayDisk

    disk = ArrayDisk(
        id="disk1",
        name="disk1",
        device="/dev/sdb",
        rotational=True,
        status="DISK_OK",
    )
    mock_unraid_client.get_array.return_value = (
        mock_unraid_client.get_array.return_value.model_copy(update={"disks": [disk]})
    )

    async with _setup_unraid_entry(hass) as entry:
        runtime = entry.runtime_data
        uuid = runtime.server_info["uuid"]
        registry = er.async_get(hass)

        def clear_btn_id() -> str | None:
            return registry.async_get_entity_id(
                "button", DOMAIN, f"{uuid}_disk_disk1_clear_statistics"
            )

        btn_id = clear_btn_id()
        assert btn_id is not None
        reg_entry = registry.async_get(btn_id)
        assert reg_entry is not None
        assert reg_entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION

        # Refreshing while the disabled entry exists does not re-add it.
        caplog.clear()
        with caplog.at_level("DEBUG"):
            await runtime.storage_coordinator.async_refresh()
            await hass.async_block_till_done()
        assert clear_btn_id() == btn_id
        assert "Not adding entity" not in caplog.text

        # Deleting the disabled registry entry lets the next refresh recreate it.
        registry.async_remove(btn_id)
        await hass.async_block_till_done()
        assert clear_btn_id() is None

        await runtime.storage_coordinator.async_refresh()
        await hass.async_block_till_done()
        assert clear_btn_id() is not None


def test_deduplicate_disks() -> None:
    """Test deduplicate_disks preserves first occurrence and deduplicates."""
    from unraid_api.models import ArrayDisk

    from custom_components.unraid.entity import deduplicate_disks

    d1 = ArrayDisk(id="disk1", name="Disk 1")
    d2 = ArrayDisk(id="disk2", name="Disk 2")
    d1_dup = ArrayDisk(id="disk1", name="Duplicate Disk 1")
    d3 = ArrayDisk(id="disk3", name="Disk 3")

    # Repeated across collections
    result = deduplicate_disks([d1, d2], [d1_dup, d3])
    assert result == [d1, d2, d3]
    assert result[0].name == "Disk 1"

    # Repeated within single collection
    result2 = deduplicate_disks([d1, d1_dup, d2])
    assert result2 == [d1, d2]

    # Individual disk argument (e.g. data.boot), None sources and None elements
    boot = ArrayDisk(id="boot_disk", name="Flash")
    result3 = deduplicate_disks([d1], None, boot, [None, d1_dup])
    assert result3 == [d1, boot]

    # Disks with empty or invalid id
    d_empty = ArrayDisk(id="", name="Empty")
    result4 = deduplicate_disks([d1, d_empty, None])
    assert result4 == [d1]

    # Generator and dict values as iterable collections
    gen = (x for x in [d1, d2])
    result5 = deduplicate_disks(gen, {"a": d3}.values())
    assert result5 == [d1, d2, d3]

    # Non-iterable or unsupported input
    assert deduplicate_disks(123) == []  # type: ignore[arg-type]


# =============================================================================
# In-place entity ID changes (#394)
# =============================================================================


@pytest.mark.parametrize(
    "entity_class", [UnraidNotificationsEventEntity, UPSEnergySensor]
)
def test_entities_with_add_hooks_opt_in_to_in_place_entity_id_changes(
    entity_class: type,
) -> None:
    """Classes overriding an add or remove hook also define the 2026.11 hook."""
    assert "async_added_to_hass" in entity_class.__dict__
    assert "async_entity_id_changed" in entity_class.__dict__
    requires_readd = getattr(entity_helper, "_entity_class_requires_readd", None)
    if requires_readd is not None:  # Home Assistant 2026.11+
        assert not requires_readd(entity_class)


def test_no_other_integration_class_overrides_an_add_or_remove_hook() -> None:
    """A new override needs the opt-in too, or 2026.11 removes and re-adds it."""
    hooks = (
        "async_prepare_to_add_to_hass",
        "async_added_to_hass",
        "async_will_remove_from_hass",
    )
    offenders = []
    for module in (binary_sensor, button, event, sensor, switch, update, entity):
        for cls in vars(module).values():
            if not isinstance(cls, type) or cls.__module__ != module.__name__:
                continue
            if any(h in cls.__dict__ for h in hooks) and (
                "async_entity_id_changed" not in cls.__dict__
            ):
                offenders.append(cls.__qualname__)
    assert offenders == []


def test_delegate_calls_the_parent_hook_when_it_exists() -> None:
    """On 2026.11 the parent hook runs; before it there is none to run."""
    parent = MagicMock()
    async_delegate_entity_id_changed(parent, "sensor.old")
    parent.async_entity_id_changed.assert_called_once_with("sensor.old")
    async_delegate_entity_id_changed(object(), "sensor.old")  # no hook: no error


@pytest.mark.parametrize(
    "entity_class", [UnraidNotificationsEventEntity, UPSEnergySensor]
)
def test_entity_id_changed_hook_runs_on_every_version(entity_class: type) -> None:
    """The hook is a no-op before 2026.11 and reaches the core hook after it."""
    instance = object.__new__(entity_class)
    calls: list[str] = []
    core_hook = getattr(entity_helper.Entity, "async_entity_id_changed", None)
    with patch.object(
        entity_helper.Entity,
        "async_entity_id_changed",
        lambda _self, old: calls.append(old),
        create=core_hook is None,
    ):
        instance.async_entity_id_changed("sensor.old_id")
    assert calls == ["sensor.old_id"]
    instance.async_entity_id_changed("sensor.old_id")  # unpatched: no error
