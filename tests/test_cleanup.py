"""Tests for the Unraid stale-entity cleanup module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.unraid import cleanup as cleanup_module
from custom_components.unraid.cleanup import (
    _MISSING_STREAK_THRESHOLD,
    _get_dynamic_resource_category,
    _is_dynamic_resource_id,
    async_cleanup_disabled_docker_entities,
    async_cleanup_disabled_ups_entities,
    async_cleanup_disabled_vm_entities,
    async_cleanup_stale_entities,
    build_expected_dynamic_unique_ids,
)
from custom_components.unraid.const import CONF_ENABLE_CONTAINER_UPDATES, DOMAIN
from custom_components.unraid.docker_entities import (
    DockerEntityKind,
    DockerEntityLifecycle,
)
from custom_components.unraid.vm_entities import VmEntityKind, VmEntityLifecycle
from tests.conftest import make_storage_data, make_system_data

# Fake server UUID used throughout these tests
_UUID = "test-server-uuid"


# =============================================================================
# _is_dynamic_resource_id helpers
# =============================================================================


class TestIsDynamicResourceId:
    """Tests for the _is_dynamic_resource_id helper."""

    # ---- dynamic patterns that MUST return True ----

    def test_container_update_entity(self) -> None:
        """Update platform uses container_update_NAME pattern."""
        assert _is_dynamic_resource_id("container_update_myapp") is True

    def test_container_update_binary_sensor(self) -> None:
        """binary_sensor update uses container_{name}_update."""
        assert _is_dynamic_resource_id("container_myapp_update") is True

    def test_container_switch(self) -> None:
        assert _is_dynamic_resource_id("container_switch_myapp") is True

    def test_container_restart(self) -> None:
        assert _is_dynamic_resource_id("container_restart_myapp") is True

    def test_container_cpu_sensor(self) -> None:
        assert _is_dynamic_resource_id("container_myapp_cpu") is True

    def test_container_memory_sensor(self) -> None:
        assert _is_dynamic_resource_id("container_myapp_memory") is True

    def test_container_memory_pct_sensor(self) -> None:
        assert _is_dynamic_resource_id("container_myapp_memory_pct") is True

    def test_container_memory_used_sensor(self) -> None:
        """Dynamic container memory used resource ID is recognized."""
        assert _is_dynamic_resource_id("container_myapp_memory_used") is True

    def test_container_memory_limit_sensor(self) -> None:
        """Dynamic container memory limit resource ID is recognized."""
        assert _is_dynamic_resource_id("container_myapp_memory_limit") is True

    def test_container_update_sensor(self) -> None:
        assert _is_dynamic_resource_id("container_myapp_update") is True

    def test_vm_switch(self) -> None:
        assert _is_dynamic_resource_id("vm_switch_myvm") is True

    def test_vm_status(self) -> None:
        """Dynamic VM status resource ID is recognized."""
        assert _is_dynamic_resource_id("vm_status_myvm") is True

    def test_vm_force_stop(self) -> None:
        assert _is_dynamic_resource_id("vm_force_stop_myvm") is True

    def test_vm_reboot(self) -> None:
        assert _is_dynamic_resource_id("vm_reboot_myvm") is True

    def test_vm_pause(self) -> None:
        assert _is_dynamic_resource_id("vm_pause_myvm") is True

    def test_vm_resume(self) -> None:
        assert _is_dynamic_resource_id("vm_resume_myvm") is True

    def test_vm_reset(self) -> None:
        assert _is_dynamic_resource_id("vm_reset_myvm") is True

    def test_disk_temp(self) -> None:
        assert _is_dynamic_resource_id("disk_sda_temp") is True

    def test_disk_errors(self) -> None:
        assert _is_dynamic_resource_id("disk_sda_errors") is True

    def test_disk_usage(self) -> None:
        assert _is_dynamic_resource_id("disk_sda_usage") is True

    def test_disk_health(self) -> None:
        assert _is_dynamic_resource_id("disk_health_sda") is True

    def test_disk_spin(self) -> None:
        assert _is_dynamic_resource_id("disk_spin_sda") is True

    def test_share_usage(self) -> None:
        assert _is_dynamic_resource_id("share_media_usage") is True

    def test_share_category(self) -> None:
        assert _get_dynamic_resource_category("share_media_usage") == "shares"

    def test_ups_battery(self) -> None:
        assert _is_dynamic_resource_id("ups_ups1_battery") is True

    def test_ups_load(self) -> None:
        assert _is_dynamic_resource_id("ups_ups1_load") is True

    def test_ups_connected(self) -> None:
        assert _is_dynamic_resource_id("ups_ups1_connected") is True

    def test_temperature_sensor_is_retained(self) -> None:
        """A missing temperature sample is not evidence of hardware removal."""
        assert _is_dynamic_resource_id("temp_coretemp_core_0") is False

    def test_network_rx(self) -> None:
        assert _is_dynamic_resource_id("network_eth0_rx") is True

    def test_network_tx(self) -> None:
        assert _is_dynamic_resource_id("network_bond0_tx") is True

    def test_network_link(self) -> None:
        assert _is_dynamic_resource_id("network_eth0_link") is True

    def test_network_speed(self) -> None:
        assert _is_dynamic_resource_id("network_eth0_speed") is True

    def test_network_ip(self) -> None:
        assert _is_dynamic_resource_id("network_eth0_ip") is True

    def test_container_autostart(self) -> None:
        assert _is_dynamic_resource_id("container_autostart_myapp") is True

    def test_disk_clear_statistics(self) -> None:
        assert _is_dynamic_resource_id("disk_sda_clear_statistics") is True

    # ---- static patterns that MUST return False ----

    def test_cpu_usage(self) -> None:
        assert _is_dynamic_resource_id("cpu_usage") is False

    def test_ram_usage(self) -> None:
        assert _is_dynamic_resource_id("ram_usage") is False

    def test_array_state(self) -> None:
        assert _is_dynamic_resource_id("array_state") is False

    def test_array_switch(self) -> None:
        assert _is_dynamic_resource_id("array_switch") is False

    def test_parity_status(self) -> None:
        assert _is_dynamic_resource_id("parity_status") is False

    def test_temperature_average_is_static(self) -> None:
        """temperature_average must never be treated as dynamic."""
        assert _is_dynamic_resource_id("temperature_average") is False

    def test_cpu_temp_is_static(self) -> None:
        """cpu_temp (legacy scalar) must not be treated as dynamic."""
        assert _is_dynamic_resource_id("cpu_temp") is False

    def test_container_updates_count_is_static(self) -> None:
        """container_updates_count is a static aggregate sensor."""
        assert _is_dynamic_resource_id("container_updates_count") is False

    def test_network_access_is_static(self) -> None:
        """network_access (infra sensor) must not be treated as dynamic."""
        assert _is_dynamic_resource_id("network_access") is False

    def test_registration_type(self) -> None:
        assert _is_dynamic_resource_id("registration_type") is False

    def test_cloud_connected(self) -> None:
        assert _is_dynamic_resource_id("cloud_connected") is False

    def test_mover_active(self) -> None:
        assert _is_dynamic_resource_id("mover_active") is False

    def test_update_all_containers_is_static(self) -> None:
        assert _is_dynamic_resource_id("update_all_containers") is False

    def test_check_container_updates_is_static(self) -> None:
        assert _is_dynamic_resource_id("check_container_updates") is False

    def test_unraid_version_is_static(self) -> None:
        assert _is_dynamic_resource_id("unraid_version") is False


class TestGetDynamicResourceCategory:
    """Tests for the _get_dynamic_resource_category helper."""

    def test_get_dynamic_resource_category(self) -> None:
        """Category helper classifies dynamic resources correctly."""
        assert _get_dynamic_resource_category("container_switch_app") == "containers"
        assert _get_dynamic_resource_category("vm_switch_win") == "vms"
        assert _get_dynamic_resource_category("ups_apc_battery") == "ups_devices"
        assert _get_dynamic_resource_category("network_eth0_rx") == "network_metrics"
        assert (
            _get_dynamic_resource_category("network_eth0_link") == "network_interfaces"
        )
        assert (
            _get_dynamic_resource_category("network_eth0_speed") == "network_interfaces"
        )
        assert _get_dynamic_resource_category("network_eth0_ip") == "network_interfaces"
        assert _get_dynamic_resource_category("disk_sda_temp") is None
        assert _get_dynamic_resource_category("container_updates_count") is None
        assert _get_dynamic_resource_category("network_access") is None


# =============================================================================
# build_expected_dynamic_unique_ids
# =============================================================================


class TestBuildExpectedDynamicUniqueIds:
    """Tests for the expected-set builder."""

    def test_empty_data_returns_empty_set(self) -> None:
        sys_data = make_system_data()
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)
        assert result == frozenset()

    def test_single_container(self) -> None:
        from unraid_api.models import DockerContainer

        container = MagicMock(spec=DockerContainer)
        container.name = "/myapp"
        container.id = "abc123"
        container.is_running = True

        sys_data = make_system_data(containers=[container])
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_container_switch_myapp" in result
        assert f"{_UUID}_container_autostart_myapp" in result
        assert f"{_UUID}_container_restart_myapp" in result
        assert f"{_UUID}_container_myapp_cpu" in result
        assert f"{_UUID}_container_myapp_memory" in result
        assert f"{_UUID}_container_myapp_memory_pct" in result
        assert f"{_UUID}_container_myapp_memory_used" in result
        assert f"{_UUID}_container_myapp_memory_limit" in result
        assert f"{_UUID}_container_myapp_update" in result
        # update platform entity (different pattern from binary_sensor)
        assert f"{_UUID}_container_update_myapp" in result

    def test_single_vm(self) -> None:
        from unraid_api.models import VmDomain

        vm = MagicMock(spec=VmDomain)
        vm.name = "windows11"
        vm.id = "vm-1"

        sys_data = make_system_data(vms=[vm])
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_vm_switch_windows11" in result
        assert f"{_UUID}_vm_status_windows11" in result
        assert f"{_UUID}_vm_force_stop_windows11" in result
        assert f"{_UUID}_vm_reboot_windows11" in result
        assert f"{_UUID}_vm_pause_windows11" in result
        assert f"{_UUID}_vm_resume_windows11" in result
        assert f"{_UUID}_vm_reset_windows11" in result

    def test_network_interface_info_ids(self) -> None:
        from unraid_api.models import InfoNetworkInterface

        iface = MagicMock(spec=InfoNetworkInterface)
        iface.name = "eth0"
        iface.id = "eth0"

        sys_data = make_system_data(network_interfaces=[iface])
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_network_eth0_link" in result
        assert f"{_UUID}_network_eth0_speed" in result
        assert f"{_UUID}_network_eth0_ip" in result

    def test_single_ups(self) -> None:
        from unraid_api.models import UPSDevice

        ups = MagicMock(spec=UPSDevice)
        ups.id = "ups1"
        ups.name = "APC"

        sys_data = make_system_data(ups_devices=[ups])
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        for suffix in (
            "battery",
            "load",
            "runtime",
            "power",
            "energy",
            "input_voltage",
            "output_voltage",
            "battery_health",
            "status",
            "connected",
        ):
            assert f"{_UUID}_ups_ups1_{suffix}" in result

    def test_disk_sensor_ids(self) -> None:
        from unraid_api.models import ArrayDisk

        disk = MagicMock(spec=ArrayDisk)
        disk.id = "sdb"

        stor_data = make_storage_data(disks=[disk])
        sys_data = make_system_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_disk_sdb_temp" in result
        assert f"{_UUID}_disk_sdb_errors" in result
        assert f"{_UUID}_disk_sdb_usage" in result
        assert f"{_UUID}_disk_health_sdb" in result
        assert f"{_UUID}_disk_spin_sdb" in result
        assert f"{_UUID}_disk_spin_status_sdb" in result
        assert f"{_UUID}_disk_sdb_clear_statistics" in result

    def test_parity_disk_ids(self) -> None:
        from unraid_api.models import ArrayDisk

        parity = MagicMock(spec=ArrayDisk)
        parity.id = "sda"

        stor_data = make_storage_data(parities=[parity])
        sys_data = make_system_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_disk_sda_temp" in result
        assert f"{_UUID}_disk_health_sda" in result

    def test_cache_disk_ids(self) -> None:
        from unraid_api.models import ArrayDisk

        cache = MagicMock(spec=ArrayDisk)
        cache.id = "nvme0n1"

        stor_data = make_storage_data(caches=[cache])
        sys_data = make_system_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_disk_nvme0n1_temp" in result

    def test_share_sensor_ids(self) -> None:
        from unraid_api.models import Share

        share = MagicMock(spec=Share)
        share.id = "media"

        stor_data = make_storage_data(shares=[share])
        sys_data = make_system_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_share_media_usage" in result

    def test_disk_with_none_id_skipped(self) -> None:
        from unraid_api.models import ArrayDisk

        disk = MagicMock(spec=ArrayDisk)
        disk.id = None

        stor_data = make_storage_data(disks=[disk])
        sys_data = make_system_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)
        # No disk_* entries should be added for a disk with id=None
        assert not any("disk_" in uid for uid in result)

    def test_network_interface_ids(self) -> None:
        iface = MagicMock()
        iface.name = "eth0"

        sys_data = make_system_data()
        sys_data.network_metrics = [iface]  # type: ignore[assignment]
        stor_data = make_storage_data()
        result = build_expected_dynamic_unique_ids(_UUID, sys_data, stor_data)

        assert f"{_UUID}_network_eth0_rx" in result
        assert f"{_UUID}_network_eth0_tx" in result


# =============================================================================
# async_cleanup_stale_entities
# =============================================================================


_SENTINEL = object()


class TestAsyncCleanupStaleEntities:
    """Integration-level tests for the full cleanup function."""

    def setup_method(self) -> None:
        """Isolate the module-level streak counters between tests."""
        cleanup_module._missing_streaks.clear()

    def _make_system_coordinator(
        self,
        *,
        last_update_success: bool = True,
        data_override: object = _SENTINEL,
        optional_query_status: dict[str, bool] | None = None,
    ) -> MagicMock:
        coord = MagicMock()
        coord.last_update_success = last_update_success
        coord.data = make_system_data() if data_override is _SENTINEL else data_override
        coord.docker_entities = DockerEntityLifecycle()
        coord.vm_entities = VmEntityLifecycle()
        coord.optional_query_status = (
            {
                "containers": True,
                "vms": True,
                "ups_devices": True,
                "network_metrics": True,
            }
            if optional_query_status is None
            else optional_query_status
        )
        return coord

    def _make_storage_coordinator(
        self,
        *,
        last_update_success: bool = True,
        data_override: object = _SENTINEL,
    ) -> MagicMock:
        coord = MagicMock()
        coord.last_update_success = last_update_success
        coord.data = (
            make_storage_data() if data_override is _SENTINEL else data_override
        )
        return coord

    def _make_entity_entry(self, unique_id: str, entity_id: str) -> MagicMock:
        entry = MagicMock()
        entry.unique_id = unique_id
        entry.entity_id = entity_id
        return entry

    async def test_skips_cleanup_when_system_update_failed(
        self, hass: HomeAssistant
    ) -> None:
        """No entities should be pruned when the system coordinator update failed."""
        sys_coord = self._make_system_coordinator(last_update_success=False)
        stor_coord = self._make_storage_coordinator()

        with patch("custom_components.unraid.cleanup.er.async_get") as mock_reg:
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )
            # The entity registry should never be queried
            mock_reg.assert_not_called()

    async def test_skips_cleanup_when_storage_update_failed(
        self, hass: HomeAssistant
    ) -> None:
        """No entities should be pruned when the storage coordinator update failed."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator(last_update_success=False)

        with patch("custom_components.unraid.cleanup.er.async_get") as mock_reg:
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )
            mock_reg.assert_not_called()

    async def test_skips_cleanup_when_coordinator_data_none(
        self, hass: HomeAssistant
    ) -> None:
        """No cleanup when coordinator data is None."""
        sys_coord = self._make_system_coordinator(data_override=None)
        stor_coord = self._make_storage_coordinator()

        with patch("custom_components.unraid.cleanup.er.async_get") as mock_reg:
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )
            mock_reg.assert_not_called()

    async def test_skips_cleanup_when_coordinator_data_wrong_type(
        self, hass: HomeAssistant
    ) -> None:
        """No cleanup when coordinator data is an unexpected type (e.g. mock dict)."""
        sys_coord = self._make_system_coordinator(data_override={})
        stor_coord = self._make_storage_coordinator()

        with patch("custom_components.unraid.cleanup.er.async_get") as mock_reg:
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )
            mock_reg.assert_not_called()

    async def test_removes_orphaned_container_entity(self, hass: HomeAssistant) -> None:
        """Entities for deleted container removed when live containers exist."""
        from unraid_api.models import DockerContainer

        live_container = MagicMock(spec=DockerContainer)
        live_container.name = "/liveapp"
        live_container.id = "live-1"
        live_container.is_running = True

        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(containers=[live_container])
        )
        stor_coord = self._make_storage_coordinator()

        orphan_switch = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp",
            "switch.server_oldapp",
        )
        orphan_cpu = self._make_entity_entry(
            f"{_UUID}_container_oldapp_cpu",
            "sensor.server_oldapp_cpu",
        )
        static_entity = self._make_entity_entry(
            f"{_UUID}_cpu_usage",
            "sensor.server_cpu",
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [
            orphan_switch,
            orphan_cpu,
            static_entity,
        ]
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_switch, orphan_cpu, static_entity],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                sys_coord.data.docker_inventory_generation += 1
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        # Orphaned container entities removed; static entity untouched
        removed_ids = {call[0][0] for call in mock_reg.async_remove.call_args_list}
        assert "switch.server_oldapp" in removed_ids
        assert "sensor.server_oldapp_cpu" in removed_ids
        assert "sensor.server_cpu" not in removed_ids

    async def test_skips_category_cleanup_when_query_failed(
        self, hass: HomeAssistant
    ) -> None:
        """Category prune is skipped when optional query failed."""
        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(containers=[])
        )
        sys_coord.optional_query_status["containers"] = False
        stor_coord = self._make_storage_coordinator()

        orphan_switch = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp",
            "switch.server_oldapp",
        )
        orphan_cpu = self._make_entity_entry(
            f"{_UUID}_container_oldapp_cpu",
            "sensor.server_oldapp_cpu",
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [
            orphan_switch,
            orphan_cpu,
        ]
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_switch, orphan_cpu],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                sys_coord.data.docker_inventory_generation += 1
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()

    async def test_removes_all_containers_when_query_succeeded_empty(
        self, hass: HomeAssistant
    ) -> None:
        """Containers are removed when query succeeded and returned 0 containers."""
        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(containers=[])
        )
        sys_coord.optional_query_status["containers"] = True
        stor_coord = self._make_storage_coordinator()

        orphan_switch = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp",
            "switch.server_oldapp",
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [orphan_switch]
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_switch],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                sys_coord.data.docker_inventory_generation += 1
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_called_once_with("switch.server_oldapp")

    async def test_skips_vm_ups_network_category_cleanup_when_queries_failed(
        self, hass: HomeAssistant
    ) -> None:
        """Category prune is skipped when VM/UPS/network queries failed."""
        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(
                vms=[],
                ups_devices=[],
                network_metrics=[],
            )
        )
        sys_coord.optional_query_status["vms"] = False
        sys_coord.optional_query_status["ups_devices"] = False
        sys_coord.optional_query_status["network_metrics"] = False
        stor_coord = self._make_storage_coordinator()

        orphan_vm = self._make_entity_entry(
            f"{_UUID}_vm_switch_win11",
            "switch.server_vm_win11",
        )
        orphan_ups = self._make_entity_entry(
            f"{_UUID}_ups_apc1_battery",
            "sensor.server_ups_apc1_battery",
        )
        orphan_net = self._make_entity_entry(
            f"{_UUID}_network_eth0_rx",
            "sensor.server_network_eth0_rx",
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [
            orphan_vm,
            orphan_ups,
            orphan_net,
        ]
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_vm, orphan_ups, orphan_net],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()
        assert f"{_UUID}_vm_switch_win11" not in cleanup_module._missing_streaks
        assert f"{_UUID}_ups_apc1_battery" not in cleanup_module._missing_streaks
        assert f"{_UUID}_network_eth0_rx" not in cleanup_module._missing_streaks

    async def test_does_not_remove_existing_container_entity(
        self, hass: HomeAssistant
    ) -> None:
        """Entities for a live container must be preserved."""
        from unraid_api.models import DockerContainer

        container = MagicMock(spec=DockerContainer)
        container.name = "/liveapp"
        container.id = "abc"
        container.is_running = True

        sys_data = make_system_data(containers=[container])
        sys_coord = self._make_system_coordinator(data_override=sys_data)
        stor_coord = self._make_storage_coordinator()

        live_switch = self._make_entity_entry(
            f"{_UUID}_container_switch_liveapp",
            "switch.server_liveapp",
        )

        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[live_switch],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()

    async def test_removes_orphaned_disk_entities(self, hass: HomeAssistant) -> None:
        """Entities for a removed disk should be pruned."""
        # Storage data has no disks
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator(
            data_override=make_storage_data(disks=[])
        )

        orphan_temp = self._make_entity_entry(
            f"{_UUID}_disk_sdb_temp",
            "sensor.server_disk_sdb_temp",
        )
        orphan_health = self._make_entity_entry(
            f"{_UUID}_disk_health_sdb",
            "binary_sensor.server_disk_sdb_health",
        )

        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_temp, orphan_health],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        removed_ids = {call[0][0] for call in mock_reg.async_remove.call_args_list}
        assert "sensor.server_disk_sdb_temp" in removed_ids
        assert "binary_sensor.server_disk_sdb_health" in removed_ids

    async def test_removes_orphaned_share_entity(self, hass: HomeAssistant) -> None:
        """Entities for a deleted share should be pruned."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator(
            data_override=make_storage_data(shares=[])
        )

        orphan_share = self._make_entity_entry(
            f"{_UUID}_share_movies_usage",
            "sensor.server_share_movies_usage",
        )

        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_share],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_called_once_with(
            "sensor.server_share_movies_usage"
        )

    async def test_skips_share_cleanup_when_query_failed(
        self, hass: HomeAssistant
    ) -> None:
        """A failed optional shares query must not prune persisted entities."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator(
            data_override=make_storage_data(shares=[])
        )
        stor_coord.optional_query_status = {"shares": False}
        orphan_share = self._make_entity_entry(
            f"{_UUID}_share_movies_usage",
            "sensor.server_share_movies_usage",
        )
        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_share],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()

    async def test_static_entities_never_removed(self, hass: HomeAssistant) -> None:
        """Static entities (cpu_usage, array_state, etc.) must never be pruned."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator()

        static_entities = [
            self._make_entity_entry(f"{_UUID}_{rid}", f"sensor.x_{rid}")
            for rid in (
                "cpu_usage",
                "ram_usage",
                "array_state",
                "temperature_average",
                "network_access",
                "container_updates_count",
                "docker_total_cpu",
                "parity_status",
                "registration_type",
                "mover_active",
                "update_all_containers",
            )
        ]

        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=static_entities,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()

    async def test_entities_from_different_server_ignored(
        self, hass: HomeAssistant
    ) -> None:
        """Entities whose unique_id prefix doesn't match server_uuid are untouched."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator()

        foreign_entity = self._make_entity_entry(
            "other-uuid_container_switch_foo",
            "switch.other_server_foo",
        )

        mock_reg = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[foreign_entity],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_reg.async_remove.assert_not_called()

    async def test_first_missing_refresh_keeps_entity(
        self, hass: HomeAssistant
    ) -> None:
        """A single refresh without the resource must NOT remove its entities."""
        from unraid_api.models import DockerContainer

        other = MagicMock(spec=DockerContainer)
        other.name = "otherapp"
        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(containers=[other])
        )
        stor_coord = self._make_storage_coordinator()

        orphan = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp", "switch.server_oldapp"
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [orphan]
        mock_reg.async_remove = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            sys_coord.data.docker_inventory_generation = 1
            async_cleanup_stale_entities(hass, "entry1", _UUID, sys_coord, stor_coord)

        mock_reg.async_remove.assert_not_called()

    async def test_streak_resets_when_resource_returns(
        self, hass: HomeAssistant
    ) -> None:
        """Alternating gaps must never reach the removal threshold."""
        from unraid_api.models import DockerContainer

        other = MagicMock(spec=DockerContainer)
        other.name = "otherapp"
        sys_coord_missing = self._make_system_coordinator(
            data_override=make_system_data(containers=[other])
        )
        container = MagicMock(spec=DockerContainer)
        container.name = "oldapp"
        sys_data_present = make_system_data()
        sys_data_present.containers = [other, container]
        sys_coord_present = self._make_system_coordinator(
            data_override=sys_data_present
        )
        stor_coord = self._make_storage_coordinator()

        orphan = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp", "switch.server_oldapp"
        )
        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [orphan]
        mock_reg.async_remove = MagicMock()
        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = []

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            # missing, present, missing, missing — never 3 consecutive
            sys_coord_present.docker_entities = sys_coord_missing.docker_entities
            for generation, coord in enumerate(
                (
                    sys_coord_missing,
                    sys_coord_present,
                    sys_coord_missing,
                    sys_coord_missing,
                ),
                start=1,
            ):
                coord.data.docker_inventory_generation = generation
                async_cleanup_stale_entities(hass, "entry1", _UUID, coord, stor_coord)

        mock_reg.async_remove.assert_not_called()

    async def test_skips_when_storage_data_not_ready(self, hass: HomeAssistant) -> None:
        """Cleanup is skipped when storage coordinator data is not UnraidStorageData."""
        sys_coord = self._make_system_coordinator()
        stor_coord = self._make_storage_coordinator(data_override=None)

        orphan = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp", "switch.server_oldapp"
        )
        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [orphan]

        with patch(
            "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
        ):
            async_cleanup_stale_entities(hass, "entry1", _UUID, sys_coord, stor_coord)

        mock_reg.async_remove.assert_not_called()

    async def test_removes_empty_orphaned_devices(self, hass: HomeAssistant) -> None:
        """Empty devices without remaining entities are removed after cleanup."""
        from unraid_api.models import DockerContainer

        live_container = MagicMock(spec=DockerContainer)
        live_container.name = "/liveapp"
        live_container.id = "live-1"
        live_container.is_running = True

        sys_coord = self._make_system_coordinator(
            data_override=make_system_data(containers=[live_container])
        )
        stor_coord = self._make_storage_coordinator()

        orphan_switch = self._make_entity_entry(
            f"{_UUID}_container_switch_oldapp",
            "switch.server_oldapp",
        )

        mock_reg = MagicMock()
        mock_reg.async_entries_for_config_entry.return_value = [orphan_switch]
        mock_reg.async_entries_for_device.return_value = []

        empty_dev = MagicMock()
        empty_dev.id = "dev_oldapp_123"
        empty_dev.name = "oldapp"

        mock_dev_reg = MagicMock()
        mock_dev_reg.async_entries_for_config_entry.return_value = [empty_dev]

        with (
            patch(
                "custom_components.unraid.cleanup.er.async_get", return_value=mock_reg
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_config_entry",
                return_value=[orphan_switch],
            ),
            patch(
                "custom_components.unraid.cleanup.er.async_entries_for_device",
                return_value=[],
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.unraid.cleanup.dr.async_entries_for_config_entry",
                return_value=[empty_dev],
            ),
        ):
            for _ in range(_MISSING_STREAK_THRESHOLD):
                sys_coord.data.docker_inventory_generation += 1
                async_cleanup_stale_entities(
                    hass, "entry1", _UUID, sys_coord, stor_coord
                )

        mock_dev_reg.async_remove_device.assert_called_once_with("dev_oldapp_123")


# =============================================================================
# async_remove_config_entry_device (in __init__.py)
# =============================================================================


class TestAsyncRemoveConfigEntryDevice:
    """Tests for the async_remove_config_entry_device function."""

    async def test_main_server_device_cannot_be_removed(
        self, hass: HomeAssistant
    ) -> None:
        """The Unraid server device must not be removable via the UI."""
        from custom_components.unraid import async_remove_config_entry_device

        entry = MagicMock()
        entry.runtime_data.server_info = {"uuid": _UUID}

        device = MagicMock()
        device.identifiers = {(DOMAIN, _UUID)}

        result = await async_remove_config_entry_device(hass, entry, device)
        assert result is False

    async def test_other_device_can_be_removed(self, hass: HomeAssistant) -> None:
        """Any non-server device can be removed from the UI."""
        from custom_components.unraid import async_remove_config_entry_device

        entry = MagicMock()
        entry.runtime_data.server_info = {"uuid": _UUID}

        device = MagicMock()
        device.identifiers = {(DOMAIN, "some-other-device-id")}

        result = await async_remove_config_entry_device(hass, entry, device)
        assert result is True


@pytest.mark.parametrize("state", ["PAUSED", "EXITED"])
def test_pause_controls_follow_reported_container_inventory(state: str) -> None:
    """Cleanup retains reported pause controls and recognizes their namespaces."""
    from unraid_api.models import DockerContainer

    from custom_components.unraid.cleanup import _is_dynamic_resource_id

    data = make_system_data(
        containers=[DockerContainer(id="ct:1", name="/web", state=state)]
    )
    expected = build_expected_dynamic_unique_ids(_UUID, data, make_storage_data())
    empty = build_expected_dynamic_unique_ids(
        _UUID, make_system_data(), make_storage_data()
    )
    for action in ("pause", "unpause"):
        resource = f"container_{action}_web"
        assert _is_dynamic_resource_id(resource)
        assert f"{_UUID}_{resource}" in expected
        assert f"{_UUID}_{resource}" not in empty


class TestAsyncCleanupDisabledDockerEntities:
    """Real-registry tests for option-driven disabled Docker entity cleanup."""

    async def test_removes_all_per_container_kinds_and_keeps_others(
        self, hass: HomeAssistant
    ) -> None:
        """Remove all 12 Docker kinds and disabled/stale records; keep others."""
        from homeassistant.helpers import device_registry as dr
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(
            domain=DOMAIN,
            unique_id=_UUID,
            options={CONF_ENABLE_CONTAINER_UPDATES: False},
        )
        entry.add_to_hass(hass)
        other_entry = MockConfigEntry(domain=DOMAIN, unique_id="other-server")
        other_entry.add_to_hass(hass)

        dev_reg = dr.async_get(hass)
        ent_reg = er.async_get(hass)

        server_device = dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, _UUID)},
            name="tower",
        )

        # All 12 per-container kinds for container "web"
        per_container_entries = [
            ent_reg.async_get_or_create(
                kind.value[0],
                DOMAIN,
                f"{_UUID}_{kind.resource_id('web')}",
                config_entry=entry,
                device_id=server_device.id,
            )
            for kind in DockerEntityKind
        ]
        # Disabled per-container entity and stale container outside inventory
        disabled_entry = ent_reg.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{_UUID}_{DockerEntityKind.CPU.resource_id('disabled_app')}",
            config_entry=entry,
            device_id=server_device.id,
            disabled_by=er.RegistryEntryDisabler.USER,
        )
        stale_entry = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{_UUID}_{DockerEntityKind.SWITCH.resource_id('old_app')}",
            config_entry=entry,
            device_id=server_device.id,
        )

        # Retained entities on the same entry
        retained_entries = [
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_container_updates_count",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_docker_total_cpu",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "button",
                DOMAIN,
                f"{_UUID}_update_all_containers",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "switch",
                DOMAIN,
                f"{_UUID}_vm_switch_ubuntu",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_cpu_usage",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_disk_sda_usage",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "switch",
                "other_integration",
                f"{_UUID}_container_switch_web",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "switch",
                DOMAIN,
                "other-server_container_switch_web",
                config_entry=other_entry,
            ),
        ]

        removed = async_cleanup_disabled_docker_entities(hass, entry, _UUID)
        assert removed == len(per_container_entries) + 2
        # Repeating cleanup on a clean registry is an idempotent no-op.
        assert async_cleanup_disabled_docker_entities(hass, entry, _UUID) == 0

        for removed_entry in [*per_container_entries, disabled_entry, stale_entry]:
            assert ent_reg.async_get(removed_entry.entity_id) is None

        for retained in retained_entries:
            assert ent_reg.async_get(retained.entity_id) is not None

        assert dev_reg.async_get(server_device.id) is not None

    async def test_legacy_placeholder_conflict_left_and_logged(
        self, hass: HomeAssistant, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Legacy raw-prefix records are left intact and logged with manual guidance."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        raw_uuid = "03000200-0400-0500-0006-000700080009"
        resolved_uuid = f"{raw_uuid}_tower"
        entry = MockConfigEntry(domain=DOMAIN, unique_id=resolved_uuid)
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        resolved_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{resolved_uuid}_container_switch_web",
            config_entry=entry,
        )
        legacy_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{raw_uuid}_container_switch_web",
            config_entry=entry,
        )

        with caplog.at_level("WARNING"):
            removed = async_cleanup_disabled_docker_entities(
                hass, entry, resolved_uuid, raw_uuid=raw_uuid
            )

        assert removed == 1
        assert ent_reg.async_get(resolved_rec.entity_id) is None
        assert ent_reg.async_get(legacy_rec.entity_id) is not None
        assert "Settings → Devices & services → Unraid → Entities" in caplog.text
        assert "server device" in caplog.text

    async def test_cleans_up_when_server_uuid_is_none(
        self, hass: HomeAssistant
    ) -> None:
        """Removes per-container and per-VM records created under a None server UUID."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.100")
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        docker_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"None_{DockerEntityKind.SWITCH.resource_id('web')}",
            config_entry=entry,
        )
        vm_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"None_{VmEntityKind.SWITCH.resource_id('ubuntu')}",
            config_entry=entry,
        )

        assert async_cleanup_disabled_docker_entities(hass, entry, None) == 1
        assert async_cleanup_disabled_vm_entities(hass, entry, None) == 1
        assert ent_reg.async_get(docker_rec.entity_id) is None
        assert ent_reg.async_get(vm_rec.entity_id) is None


class TestAsyncCleanupDisabledVmEntities:
    """Real-registry tests for option-driven disabled VM entity cleanup."""

    async def test_removes_all_per_vm_kinds_and_keeps_others(
        self, hass: HomeAssistant
    ) -> None:
        """Remove all 7 VM kinds and disabled/stale records; keep others."""
        from homeassistant.helpers import device_registry as dr
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain=DOMAIN, unique_id=_UUID)
        entry.add_to_hass(hass)
        other_entry = MockConfigEntry(domain=DOMAIN, unique_id="other-server")
        other_entry.add_to_hass(hass)

        dev_reg = dr.async_get(hass)
        ent_reg = er.async_get(hass)

        server_device = dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, _UUID)},
            name="tower",
        )

        per_vm_entries = [
            ent_reg.async_get_or_create(
                kind.value[0],
                DOMAIN,
                f"{_UUID}_{kind.resource_id('ubuntu')}",
                config_entry=entry,
                device_id=server_device.id,
            )
            for kind in VmEntityKind
        ]
        disabled_entry = ent_reg.async_get_or_create(
            "sensor",
            DOMAIN,
            f"{_UUID}_{VmEntityKind.STATUS.resource_id('disabled_vm')}",
            config_entry=entry,
            device_id=server_device.id,
            disabled_by=er.RegistryEntryDisabler.USER,
        )
        stale_entry = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{_UUID}_{VmEntityKind.SWITCH.resource_id('old_vm')}",
            config_entry=entry,
            device_id=server_device.id,
        )

        retained_entries = [
            ent_reg.async_get_or_create(
                "switch",
                DOMAIN,
                f"{_UUID}_{DockerEntityKind.SWITCH.resource_id('web')}",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_cpu_usage",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{_UUID}_disk_sda_usage",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "switch",
                "other_integration",
                f"{_UUID}_vm_switch_ubuntu",
                config_entry=entry,
                device_id=server_device.id,
            ),
            ent_reg.async_get_or_create(
                "switch",
                DOMAIN,
                "other-server_vm_switch_ubuntu",
                config_entry=other_entry,
            ),
        ]

        removed = async_cleanup_disabled_vm_entities(hass, entry, _UUID)
        assert removed == len(per_vm_entries) + 2

        for removed_entry in [*per_vm_entries, disabled_entry, stale_entry]:
            assert ent_reg.async_get(removed_entry.entity_id) is None

        for retained in retained_entries:
            assert ent_reg.async_get(retained.entity_id) is not None

        assert dev_reg.async_get(server_device.id) is not None

    async def test_legacy_placeholder_conflict_left_and_logged(
        self, hass: HomeAssistant, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Leave legacy raw-prefix VM records intact and log manual guidance."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        raw_uuid = "03000200-0400-0500-0006-000700080009"
        resolved_uuid = f"{raw_uuid}_tower"
        entry = MockConfigEntry(domain=DOMAIN, unique_id=resolved_uuid)
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        resolved_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{resolved_uuid}_vm_switch_ubuntu",
            config_entry=entry,
        )
        legacy_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"{raw_uuid}_vm_switch_ubuntu",
            config_entry=entry,
        )

        with caplog.at_level("WARNING"):
            removed = async_cleanup_disabled_vm_entities(
                hass, entry, resolved_uuid, raw_uuid=raw_uuid
            )

        assert removed == 1
        assert ent_reg.async_get(resolved_rec.entity_id) is None
        assert ent_reg.async_get(legacy_rec.entity_id) is not None
        assert "Settings → Devices & services → Unraid → Entities" in caplog.text
        assert "server device" in caplog.text

    async def test_cleans_up_when_server_uuid_is_none(
        self, hass: HomeAssistant
    ) -> None:
        """Removes per-container and per-VM records created under a None server UUID."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.100")
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        docker_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"None_{DockerEntityKind.SWITCH.resource_id('web')}",
            config_entry=entry,
        )
        vm_rec = ent_reg.async_get_or_create(
            "switch",
            DOMAIN,
            f"None_{VmEntityKind.SWITCH.resource_id('ubuntu')}",
            config_entry=entry,
        )

        assert async_cleanup_disabled_docker_entities(hass, entry, None) == 1
        assert async_cleanup_disabled_vm_entities(hass, entry, None) == 1
        assert ent_reg.async_get(docker_rec.entity_id) is None
        assert ent_reg.async_get(vm_rec.entity_id) is None


class TestAsyncCleanupDisabledUpsEntities:
    """Tests for removing UPS entity records when UPS monitoring is off."""

    async def test_removes_only_ups_records_of_this_server(
        self, hass: HomeAssistant
    ) -> None:
        """Remove UPS records of this entry and server, and keep the rest."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain=DOMAIN, unique_id=_UUID)
        entry.add_to_hass(hass)
        other_entry = MockConfigEntry(domain=DOMAIN, unique_id="other-server")
        other_entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        ups_entries = [
            ent_reg.async_get_or_create(
                "sensor", DOMAIN, f"{_UUID}_ups_ups:1_battery", config_entry=entry
            ),
            ent_reg.async_get_or_create(
                "sensor", DOMAIN, f"{_UUID}_ups_ups:1_status", config_entry=entry
            ),
            ent_reg.async_get_or_create(
                "binary_sensor",
                DOMAIN,
                f"{_UUID}_ups_ups:1_connected",
                config_entry=entry,
            ),
        ]
        retained_entries = [
            ent_reg.async_get_or_create(
                "sensor", DOMAIN, f"{_UUID}_cpu_usage", config_entry=entry
            ),
            ent_reg.async_get_or_create(
                "sensor",
                "other_integration",
                f"{_UUID}_ups_ups:1_battery",
                config_entry=entry,
            ),
            ent_reg.async_get_or_create(
                "sensor",
                DOMAIN,
                "other-server_ups_ups:1_battery",
                config_entry=other_entry,
            ),
        ]

        assert async_cleanup_disabled_ups_entities(hass, entry, _UUID) == len(
            ups_entries
        )
        for removed in ups_entries:
            assert ent_reg.async_get(removed.entity_id) is None
        for retained in retained_entries:
            assert ent_reg.async_get(retained.entity_id) is not None

    async def test_legacy_placeholder_conflict_left_and_logged(
        self, hass: HomeAssistant, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Leave legacy raw-prefix UPS records intact and log manual guidance."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        raw_uuid = "03000200-0400-0500-0006-000700080009"
        resolved_uuid = f"{raw_uuid}_tower"
        entry = MockConfigEntry(domain=DOMAIN, unique_id=resolved_uuid)
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)

        resolved_rec = ent_reg.async_get_or_create(
            "sensor", DOMAIN, f"{resolved_uuid}_ups_ups:1_battery", config_entry=entry
        )
        legacy_rec = ent_reg.async_get_or_create(
            "sensor", DOMAIN, f"{raw_uuid}_ups_ups:1_battery", config_entry=entry
        )

        with caplog.at_level("WARNING"):
            removed = async_cleanup_disabled_ups_entities(
                hass, entry, resolved_uuid, raw_uuid=raw_uuid
            )

        assert removed == 1
        assert ent_reg.async_get(resolved_rec.entity_id) is None
        assert ent_reg.async_get(legacy_rec.entity_id) is not None
        assert "Settings → Devices & services → Unraid → Entities" in caplog.text

    async def test_cleans_up_when_server_uuid_is_none(
        self, hass: HomeAssistant
    ) -> None:
        """Remove UPS records created under a None server UUID."""
        from homeassistant.helpers import entity_registry as er
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.1.100")
        entry.add_to_hass(hass)
        ent_reg = er.async_get(hass)
        ups_rec = ent_reg.async_get_or_create(
            "sensor", DOMAIN, "None_ups_ups:1_battery", config_entry=entry
        )

        assert async_cleanup_disabled_ups_entities(hass, entry, None) == 1
        assert ent_reg.async_get(ups_rec.entity_id) is None
