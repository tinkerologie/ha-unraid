"""Data update coordinators for Unraid integration."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from functools import cached_property, partial
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import update_coordinator as ha_update_coordinator
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)
from packaging.version import InvalidVersion, Version
from unraid_api import (
    MIN_STANDBY_SAFE_TEMPERATURE_API_VERSION,
    ServerInfo,
    SystemMetrics,
    UnraidArray,
    UnraidClient,
)
from unraid_api.exceptions import (
    UnraidAPIError,
    UnraidAuthenticationError,
    UnraidConnectionError,
    UnraidTimeoutError,
)
from unraid_api.models import (
    ArrayCapacity,
    ArrayDisk,
    Cloud,
    Connect,
    DockerContainer,
    InfoNetworkInterface,
    Network,
    NetworkMetrics,
    NotificationOverview,
    ParityCheck,
    ParityHistoryEntry,
    PluginInstallOperation,
    Registration,
    RemoteAccess,
    Service,
    Share,
    UPSDevice,
    Vars,
    VmDomain,
)

from .array_operation import ArrayOperation
from .const import (
    CONF_ENABLE_DOCKER_MONITORING,
    CONF_ENABLE_UPS_MONITORING,
    CONF_ENABLE_VM_MONITORING,
    DEFAULT_ENABLE_DOCKER_MONITORING,
    DEFAULT_ENABLE_UPS_MONITORING,
    DEFAULT_ENABLE_VM_MONITORING,
    DOCKER_POLL_INTERVAL,
    DOCKER_UPDATE_STATUS_UNKNOWN,
    DOMAIN,
    INFRA_POLL_INTERVAL,
    STORAGE_POLL_INTERVAL,
    SYSTEM_POLL_INTERVAL,
    UPS_BACKOFF_FAILURE_THRESHOLD,
    UPS_BACKOFF_INTERVAL,
)
from .docker_entities import DockerEntityLifecycle, container_name
from .notification_events import NotificationEventDelivery
from .vm_entities import VmEntityLifecycle

if TYPE_CHECKING:
    from unraid_api.models import ContainerUpdateStatus

_LOGGER = logging.getLogger(__name__)

# UpdateFailedUnreachable was added in Home Assistant Core 2026.12.
# Fall back to UpdateFailed on older supported releases (2026.9-2026.11).
UpdateFailedUnreachable: type[UpdateFailed] = getattr(
    ha_update_coordinator, "UpdateFailedUnreachable", UpdateFailed
)


@dataclass
class UnraidSystemData:
    """Data class for system coordinator data using library models."""

    info: ServerInfo
    metrics: SystemMetrics
    containers: list[DockerContainer] = field(default_factory=list)
    vms: list[VmDomain] = field(default_factory=list)
    ups_devices: list[UPSDevice] = field(default_factory=list)
    notification_overview: NotificationOverview | None = None
    notifications_unread: int = 0
    mover_active: bool | None = None
    network_metrics: list[NetworkMetrics] = field(default_factory=list)
    network_interfaces: list[InfoNetworkInterface] = field(default_factory=list)
    plugin_operations: list[PluginInstallOperation] = field(default_factory=list)
    docker_inventory_generation: int = 0
    docker_update_statuses: tuple[ContainerUpdateStatus, ...] = ()
    vm_inventory_generation: int = 0

    @cached_property
    def _unknown_docker_update_names(self) -> frozenset[str]:
        """Index explicit unknowns, including duplicates with conflicting statuses."""
        return frozenset(
            container_name(status.name)
            for status in self.docker_update_statuses
            if status.updateStatus is None
            or status.updateStatus.upper() == DOCKER_UPDATE_STATUS_UNKNOWN
        )

    def container_update_available(self, container: DockerContainer) -> bool | None:
        """Use an explicit unknown status or fall back to the inventory flag."""
        if container_name(container.name) in self._unknown_docker_update_names:
            return None
        return container.isUpdateAvailable


@dataclass
class UnraidStorageData:
    """Data class for storage coordinator data using library models."""

    array: UnraidArray
    shares: list[Share] = field(default_factory=list)
    parity_history: list[ParityHistoryEntry] = field(default_factory=list)
    operation: ArrayOperation = field(default_factory=ArrayOperation)

    # Convenience properties delegating to array
    @property
    def array_state(self) -> str | None:
        """Return array state."""
        return self.array.state

    @property
    def capacity(self) -> ArrayCapacity | None:
        """Return array capacity."""
        return self.array.capacity

    @property
    def parity_status(self) -> ParityCheck | None:
        """Return parity check status."""
        return self.array.parityCheckStatus

    @property
    def boot(self) -> ArrayDisk | None:
        """Return boot/flash device, falling back to bootDevices[0]."""
        if self.array.boot is not None:
            return self.array.boot
        if self.array.bootDevices:
            return self.array.bootDevices[0]
        return None

    @property
    def disks(self) -> list[ArrayDisk]:
        """Return data disks."""
        return self.array.disks

    @property
    def parities(self) -> list[ArrayDisk]:
        """Return parity disks."""
        return self.array.parities

    @property
    def caches(self) -> list[ArrayDisk]:
        """Return cache disks."""
        return self.array.caches


class UnraidSystemCoordinator(TimestampDataUpdateCoordinator[UnraidSystemData]):
    """Coordinator for Unraid system data (polls every 30 seconds)."""

    def __init__(
        self,
        hass: HomeAssistant,
        api_client: UnraidClient,
        server_name: str,
        config_entry: ConfigEntry,
        server_info: ServerInfo,
    ) -> None:
        """
        Initialize the system coordinator.

        Args:
            hass: Home Assistant instance
            api_client: Unraid API client (from unraid_api library)
            server_name: Server name for logging
            config_entry: The config entry for this coordinator
            server_info: Server identification data fetched once at setup. This
                is static (UUID, model, CPU, OS, versions) so it is reused on
                every poll instead of re-querying it every 30 seconds.

        """
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"{server_name} System",
            update_interval=timedelta(seconds=SYSTEM_POLL_INTERVAL),
            config_entry=config_entry,
        )
        self.api_client = api_client
        self._server_name = server_name
        self._previously_unavailable = False
        # Static server info captured at setup; never re-queried on the hot path.
        self._server_info = server_info
        # Temperature collection is safe for sleeping disks only after the API
        # switched to standby-aware SMART reads. Decide once from setup data.
        try:
            self._use_temperature_metrics = Version(
                server_info.api_version or ""
            ) >= Version(MIN_STANDBY_SAFE_TEMPERATURE_API_VERSION)
        except InvalidVersion:
            self._use_temperature_metrics = False
        _LOGGER.debug(
            "System metrics temperature collection %s for API version %s",
            "enabled" if self._use_temperature_metrics else "disabled",
            server_info.api_version,
        )
        # Docker container list is polled at DOCKER_POLL_INTERVAL rather than on
        # every system poll. Between fetches the last result is reused so docker
        # entities stay populated. async_request_docker_refresh() forces an
        # immediate re-fetch after a container control action.
        self._cached_containers: list[DockerContainer] = []
        self._cached_docker_update_statuses: tuple[ContainerUpdateStatus, ...] = ()
        self._last_docker_refresh: float = -DOCKER_POLL_INTERVAL
        self._force_docker_refresh: bool = True
        self._docker_inventory_generation = 0
        self.docker_entities = DockerEntityLifecycle(
            enabled=bool(
                config_entry.options.get(
                    CONF_ENABLE_DOCKER_MONITORING, DEFAULT_ENABLE_DOCKER_MONITORING
                )
            )
        )
        # Cached VM list to keep the last known-good value across failed
        # optional queries.
        self._cached_vms: list[VmDomain] = []
        self._vm_inventory_generation = 0
        self.vm_entities = VmEntityLifecycle(
            enabled=bool(
                config_entry.options.get(
                    CONF_ENABLE_VM_MONITORING, DEFAULT_ENABLE_VM_MONITORING
                )
            )
        )
        # Cached UPS device list to keep the last known-good value across
        # failed optional queries.
        self._cached_ups_devices: list[UPSDevice] = []
        # When UPS monitoring is off, the UPS query never runs (#469).
        self.ups_monitoring_enabled = bool(
            config_entry.options.get(
                CONF_ENABLE_UPS_MONITORING, DEFAULT_ENABLE_UPS_MONITORING
            )
        )
        # UPS query backoff state (see _query_ups_if_due).
        self._ups_seen = False
        self._ups_consecutive_failures = 0
        self._last_ups_query: float | None = None
        # Cached network metrics list to keep the last known-good value across
        # failed optional queries.
        self._cached_network_metrics: list[NetworkMetrics] = []
        # Cached network interfaces list to keep the last known-good value across
        # failed optional queries.
        self._cached_network_interfaces: list[InfoNetworkInterface] = []
        # Cached plugin operations list to keep the last known-good value across
        # failed optional queries.
        self._cached_plugin_operations: list[PluginInstallOperation] = []
        # Status of the last optional query per category (True if succeeded,
        # False if failed).
        self._optional_query_status: dict[str, bool] = {
            "containers": True,
            "container_update_statuses": True,
            "vms": True,
            "ups_devices": True,
            "network_metrics": True,
            "network_interfaces": True,
            "plugin_operations": True,
        }
        self.notification_events = NotificationEventDelivery(
            read_unread=partial(
                api_client.typed_get_notifications,
                notification_type="UNREAD",
                limit=200,
                offset=0,
            ),
            store=Store[dict[str, list[str]]](
                hass,
                version=1,
                key=f"{DOMAIN}.{config_entry.entry_id}.notifications",
            ),
            server_name=server_name,
        )

    async def _query_optional_docker(self) -> list[DockerContainer] | None:
        """
        Query Docker containers (fails gracefully if Docker not enabled or query fails).

        Returns:
            list[DockerContainer] on success (including [] if no containers exist),
            or None if the query failed.

        Uses the lightweight typed_get_containers_safe() variant: the full
        query's sizeRootFs/sizeRw/sizeLog fields make the Docker daemon
        compute writable-layer sizes on every poll, causing multi-second CPU
        spikes on the Unraid server (#237). The safe variant returns every
        field this integration consumes.

        """
        try:
            return await self.api_client.typed_get_containers_safe()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Docker data not available: %s", err)
            return None

    async def _query_optional_container_update_statuses(
        self,
    ) -> list[ContainerUpdateStatus] | None:
        """Fetch WebGUI update statuses when the optional API field is available."""
        try:
            return await self.api_client.get_container_update_statuses()
        except UnraidAuthenticationError:
            raise
        except UnraidAPIError as err:
            _LOGGER.debug("Container update statuses not available: %s", err)
            return None

    async def _query_optional_vms(self) -> list[VmDomain] | None:
        """
        Query VMs (fails gracefully if VMs not enabled or query fails).

        Returns:
            list[VmDomain] on success (including [] if no VMs exist),
            or None if the query failed.

        """
        try:
            return await self.api_client.typed_get_vms()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("VM data not available: %s", err)
            return None

    async def _query_optional_ups(self) -> list[UPSDevice] | None:
        """
        Query UPS devices (fails gracefully if no UPS configured or query fails).

        Returns:
            list[UPSDevice] on success (including [] if no UPS devices exist),
            or None if the query failed.

        """
        try:
            result = await self.api_client.typed_get_ups_devices()
        except UnraidAuthenticationError:
            raise
        except (UnraidConnectionError, UnraidTimeoutError) as err:
            # Transient transport failure: not counted toward the UPS backoff.
            _LOGGER.debug("UPS data not available: %s", err)
            return None
        except UnraidAPIError as err:
            # The server rejected the query (for example, no UPS daemon runs).
            _LOGGER.debug("UPS data not available: %s", err)
            self._ups_consecutive_failures += 1
            if self._ups_consecutive_failures == UPS_BACKOFF_FAILURE_THRESHOLD and (
                not self._ups_seen
            ):
                _LOGGER.debug(
                    "UPS query failed %d times for %s with no UPS seen; "
                    "retrying every %d seconds",
                    self._ups_consecutive_failures,
                    self._server_name,
                    UPS_BACKOFF_INTERVAL,
                )
            return None

        self._ups_consecutive_failures = 0
        if result:
            self._ups_seen = True
        return result

    @property
    def _ups_backoff_active(self) -> bool:
        """Return True if the UPS query runs at the slower backoff cadence."""
        return (
            not self._ups_seen
            and self._ups_consecutive_failures >= UPS_BACKOFF_FAILURE_THRESHOLD
        )

    def request_ups_query(self) -> None:
        """Make the next system poll query UPS devices, also during backoff."""
        self._last_ups_query = None

    async def _query_ups_if_due(self) -> list[UPSDevice] | None:
        """
        Query UPS devices, with a slower cadence for servers without a UPS.

        A server with no UPS daemon rejects each upsDevices query, and the
        Unraid API logs each rejection as an error with a stack trace. After
        UPS_BACKOFF_FAILURE_THRESHOLD consecutive rejections with no UPS seen
        since setup, query only every UPS_BACKOFF_INTERVAL seconds, or at the
        next poll after request_ups_query(). Connection errors and timeouts
        do not count. When a UPS was seen, the query runs on each poll.

        When UPS monitoring is off, no query runs and the result is empty.

        Returns:
            Same as _query_optional_ups(). Also None when the query is skipped
            during backoff, and [] when UPS monitoring is off.

        """
        if not self.ups_monitoring_enabled:
            # A successful empty inventory. Setup already removed the UPS
            # entities (async_cleanup_disabled_ups_entities), so stale-entity
            # cleanup has nothing to remove for UPS.
            return []

        now = time.monotonic()
        if (
            self._ups_backoff_active
            and self._last_ups_query is not None
            and now - self._last_ups_query < UPS_BACKOFF_INTERVAL
        ):
            return None

        self._last_ups_query = now
        return await self._query_optional_ups()

    async def _query_optional_network_metrics(self) -> list[NetworkMetrics] | None:
        """
        Query per-interface network metrics (fails gracefully).

        Returns:
            list[NetworkMetrics] on success (including [] if no interfaces exist),
            or None if the query failed.

        Requires Unraid API 4.35.0+ (metrics.network); older servers raise
        UnraidAPIError from the library's capability check, which is cheap
        after the first call because capabilities are cached.

        """
        try:
            return await self.api_client.get_network_metrics()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Network metrics not available: %s", err)
            return None

    async def _query_optional_network_interfaces(
        self,
    ) -> list[InfoNetworkInterface] | None:
        """
        Query per-interface network details (fails gracefully).

        Returns:
            list[InfoNetworkInterface] on success, or None if the query failed.

        """
        try:
            return await self.api_client.typed_get_network_interfaces()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Network interfaces not available: %s", err)
            return None

    async def _query_optional_mover_status(self) -> bool | None:
        """Query mover active status (fails gracefully)."""
        try:
            vars_data = await self.api_client.typed_get_vars()
            if vars_data is None:
                return None
            return vars_data.share_mover_active
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Mover status data not available: %s", err)
            return None

    async def _query_optional_plugin_operations(
        self,
    ) -> list[PluginInstallOperation] | None:
        """
        Query in-progress plugin operations (fails gracefully).

        Returns:
            list[PluginInstallOperation] on success, or None if the query failed.

        """
        try:
            return await self.api_client.get_plugin_install_operations()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Plugin operations not available: %s", err)
            return None
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Plugin operations query failed: %s", err)
            return None

    async def async_request_docker_refresh(self) -> None:
        """
        Request a refresh that also re-fetches the Docker container list.

        Docker data is normally throttled to DOCKER_POLL_INTERVAL, but container
        control actions (start/stop/update) need the new state reflected
        immediately, so this bypasses the throttle for the next update.
        """
        self._force_docker_refresh = True
        await self.async_request_refresh()

    # Action wrappers for entity control operations
    async def async_start_container(self, container_id: str) -> None:
        """Start a Docker container."""
        await self.api_client.start_container(container_id)

    async def async_stop_container(self, container_id: str) -> None:
        """Stop a Docker container."""
        await self.api_client.stop_container(container_id)

    async def async_restart_container(self, container_id: str) -> None:
        """Restart a Docker container."""
        await self.api_client.restart_container(container_id)

    async def async_pause_container(self, container_id: str) -> None:
        """Pause a running Docker container."""
        await self.api_client.pause_container(container_id)

    async def async_unpause_container(self, container_id: str) -> None:
        """Unpause a paused Docker container."""
        await self.api_client.unpause_container(container_id)

    async def async_update_container(self, container_id: str) -> None:
        """Update a Docker container to its latest image."""
        await self.api_client.update_container(container_id)

    async def async_update_all_containers(self) -> None:
        """Update every container with a pending image update (API 4.35+)."""
        await self.api_client.update_all_containers()

    async def async_update_container_autostart(
        self,
        container_id: str,
        *,
        auto_start: bool,
    ) -> None:
        """Update container autostart configuration (API 4.37.0+ / unraid-api 1.13+)."""
        await self.api_client.update_container_autostart(
            [{"id": container_id, "autoStart": auto_start}]
        )
        await self.async_request_docker_refresh()

    async def async_refresh_docker_digests(self) -> None:
        """Force a re-check of remote image digests (the WebGUI 'check for updates')."""
        await self.api_client.refresh_docker_digests()

    async def async_start_vm(self, vm_id: str) -> None:
        """Start a virtual machine."""
        await self.api_client.start_vm(vm_id)

    async def async_stop_vm(self, vm_id: str) -> None:
        """Stop a virtual machine."""
        await self.api_client.stop_vm(vm_id)

    async def async_force_stop_vm(self, vm_id: str) -> None:
        """Force stop a virtual machine."""
        await self.api_client.force_stop_vm(vm_id)

    async def async_reboot_vm(self, vm_id: str) -> None:
        """Reboot a virtual machine."""
        await self.api_client.reboot_vm(vm_id)

    async def async_pause_vm(self, vm_id: str) -> None:
        """Pause a virtual machine."""
        await self.api_client.pause_vm(vm_id)

    async def async_resume_vm(self, vm_id: str) -> None:
        """Resume a virtual machine."""
        await self.api_client.resume_vm(vm_id)

    async def async_reset_vm(self, vm_id: str) -> None:
        """Reset a virtual machine."""
        await self.api_client.reset_vm(vm_id)

    async def async_archive_all_notifications(self) -> None:
        """Archive all notifications."""
        await self.api_client.archive_all_notifications()

    async def async_delete_all_notifications(self) -> None:
        """Delete all archived notifications."""
        await self.api_client.delete_all_notifications()

    async def async_recalculate_notifications(self) -> None:
        """Recalculate notification overview counts (unraid-api 1.13+)."""
        await self.api_client.recalculate_notification_overview()
        await self.async_request_refresh()

    async def _async_fetch_optional_system_data(
        self,
    ) -> tuple[
        list[DockerContainer],
        list[VmDomain],
        list[UPSDevice],
        bool | None,
        list[NetworkMetrics],
        list[InfoNetworkInterface],
        list[PluginInstallOperation],
    ]:
        """Fetch optional system data with throttling and cache fallback."""
        fetch_docker = self._force_docker_refresh or (
            time.monotonic() - self._last_docker_refresh >= DOCKER_POLL_INTERVAL
        )
        if fetch_docker:
            # Consume this request before I/O so a newer request can queue a refresh.
            self._force_docker_refresh = False
            (
                (docker_result, update_statuses, vms_result, ups_result, mover_active),
                (network_result, network_ifaces_result, plugin_ops_result),
            ) = await asyncio.gather(
                asyncio.gather(
                    self._query_optional_docker(),
                    self._query_optional_container_update_statuses(),
                    self._query_optional_vms(),
                    self._query_ups_if_due(),
                    self._query_optional_mover_status(),
                ),
                asyncio.gather(
                    self._query_optional_network_metrics(),
                    self._query_optional_network_interfaces(),
                    self._query_optional_plugin_operations(),
                ),
            )
            self._optional_query_status["containers"] = docker_result is not None
            if docker_result is not None:
                self._cached_containers = docker_result
                self._docker_inventory_generation += 1
            self._optional_query_status["container_update_statuses"] = (
                update_statuses is not None
            )
            if update_statuses is not None:
                self._cached_docker_update_statuses = tuple(update_statuses)
            self._last_docker_refresh = time.monotonic()
        else:
            (
                vms_result,
                ups_result,
                mover_active,
                network_result,
                network_ifaces_result,
                plugin_ops_result,
            ) = await asyncio.gather(
                self._query_optional_vms(),
                self._query_ups_if_due(),
                self._query_optional_mover_status(),
                self._query_optional_network_metrics(),
                self._query_optional_network_interfaces(),
                self._query_optional_plugin_operations(),
            )

        self._optional_query_status["vms"] = vms_result is not None
        if vms_result is not None:
            self._cached_vms = vms_result
            self._vm_inventory_generation += 1

        self._optional_query_status["ups_devices"] = ups_result is not None
        if ups_result is not None:
            self._cached_ups_devices = ups_result

        self._optional_query_status["network_metrics"] = network_result is not None
        if network_result is not None:
            self._cached_network_metrics = network_result

        self._optional_query_status["network_interfaces"] = (
            network_ifaces_result is not None
        )
        if network_ifaces_result is not None:
            self._cached_network_interfaces = network_ifaces_result

        self._optional_query_status["plugin_operations"] = plugin_ops_result is not None
        if plugin_ops_result is not None:
            self._cached_plugin_operations = plugin_ops_result

        return (
            self._cached_containers,
            self._cached_vms,
            self._cached_ups_devices,
            mover_active,
            self._cached_network_metrics,
            self._cached_network_interfaces,
            self._cached_plugin_operations,
        )

    @property
    def optional_query_status(self) -> dict[str, bool]:
        """Return the status of the last optional queries per category."""
        return self._optional_query_status

    async def _async_update_data(self) -> UnraidSystemData:
        """
        Fetch system data from Unraid server using library typed methods.

        Returns:
            UnraidSystemData containing server info, metrics, docker, vms, ups

        Raises:
            UpdateFailed: If update fails

        """
        _LOGGER.debug("Starting system data update")
        try:
            # Phase 1: Required calls — run concurrently.
            # Older/unknown APIs must omit temperature queries to preserve standby.
            get_metrics = (
                self.api_client.get_system_metrics
                if self._use_temperature_metrics
                else self.api_client.get_system_metrics_safe
            )
            metrics, notifications = await asyncio.gather(
                get_metrics(),
                self.api_client.get_notification_overview(),
            )
            info = self._server_info

            # Phase 2: Optional services — run concurrently; each fails gracefully.
            (
                containers,
                vms,
                ups_devices,
                mover_active,
                network_metrics,
                network_interfaces,
                plugin_operations,
            ) = await self._async_fetch_optional_system_data()

            # Log recovery if previously unavailable
            if self._previously_unavailable:
                _LOGGER.info(
                    "Connection restored to Unraid server %s", self._server_name
                )
                self._previously_unavailable = False

            _LOGGER.debug("System data update completed successfully")

            try:
                await self.notification_events.async_reconcile()
            except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
                _LOGGER.debug(
                    "Skipping notification event processing due to API issue: %s",
                    err,
                )
            except Exception:
                _LOGGER.exception(
                    "Unexpected notification event processing failure on %s",
                    self._server_name,
                )

            return UnraidSystemData(
                info=info,
                metrics=metrics,
                containers=containers,
                vms=vms,
                ups_devices=ups_devices,
                notification_overview=notifications,
                notifications_unread=notifications.unread.total
                if notifications.unread
                else 0,
                mover_active=mover_active,
                network_metrics=network_metrics,
                network_interfaces=network_interfaces,
                plugin_operations=plugin_operations,
                docker_inventory_generation=self._docker_inventory_generation,
                docker_update_statuses=self._cached_docker_update_statuses,
                vm_inventory_generation=self._vm_inventory_generation,
            )

        except UnraidAuthenticationError as err:
            self._previously_unavailable = True
            msg = f"Authentication failed: {err}"
            _LOGGER.error("System data update failed: %s", msg)
            raise ConfigEntryAuthFailed(msg) from err
        # RuntimeError: catch aiohttp session-closed errors during HA shutdown
        except (UnraidConnectionError, UnraidTimeoutError, RuntimeError) as err:
            self._previously_unavailable = True
            msg = f"Connection error: {err}"
            raise UpdateFailedUnreachable(msg) from err
        except UnraidAPIError as err:
            self._previously_unavailable = True
            msg = f"API error: {err}"
            _LOGGER.exception("System data update failed: %s", msg)
            raise UpdateFailed(msg) from err


class UnraidStorageCoordinator(TimestampDataUpdateCoordinator[UnraidStorageData]):
    """Coordinator for Unraid storage data (polls every 5 minutes)."""

    def __init__(
        self,
        hass: HomeAssistant,
        api_client: UnraidClient,
        server_name: str,
        config_entry: ConfigEntry,
    ) -> None:
        """
        Initialize the storage coordinator.

        Args:
            hass: Home Assistant instance
            api_client: Unraid API client (from unraid_api library)
            server_name: Server name for logging
            config_entry: The config entry for this coordinator

        """
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"{server_name} Storage",
            update_interval=timedelta(seconds=STORAGE_POLL_INTERVAL),
            config_entry=config_entry,
        )
        self.api_client = api_client
        self._server_name = server_name
        self._previously_unavailable = False
        # Shares are optional: preserve the last known-good list when the
        # separate shares query fails so cleanup cannot prune healthy entities.
        self._cached_shares: list[Share] = []
        self._optional_query_status: dict[str, bool] = {"shares": True}

    async def _query_optional_shares(self) -> list[Share] | None:
        """
        Query shares separately to handle servers with problematic shares.

        Some Unraid servers have shares where the GraphQL API returns null for
        the 'id' field, causing the entire shares query to fail. By querying
        shares separately, we can gracefully handle this and still return
        array/disk data even if shares fail.
        """
        try:
            return await self.api_client.typed_get_shares()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            # Log at debug level - shares are optional/nice-to-have
            _LOGGER.debug(
                "Shares query failed (will continue without share data): %s", err
            )
            return None

    @property
    def optional_query_status(self) -> dict[str, bool]:
        """Return the status of the last optional queries per category."""
        return self._optional_query_status

    async def _query_optional_parity_history(self) -> list[ParityHistoryEntry]:
        """Query parity history (fails gracefully)."""
        try:
            return await self.api_client.get_parity_history()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Parity history not available: %s", err)
            return []

    async def _query_optional_operation_vars(self) -> Vars | None:
        """Fetch the current operation variables without caching failed reads."""
        try:
            return await self.api_client.typed_get_vars()
        except UnraidAuthenticationError:
            raise
        except UnraidAPIError as err:
            _LOGGER.debug("Array operation data not available: %s", err)
            return None

    # Action wrappers for entity control operations
    async def async_start_array(self) -> None:
        """Start the Unraid array."""
        await self.api_client.start_array()

    async def async_stop_array(self) -> None:
        """Stop the Unraid array."""
        await self.api_client.stop_array()

    async def async_start_parity_check(self, *, correct: bool) -> None:
        """Start a parity check."""
        await self.api_client.start_parity_check(correct=correct)

    async def async_cancel_parity_check(self) -> None:
        """Cancel a running parity check."""
        await self.api_client.cancel_parity_check()

    async def async_pause_parity_check(self) -> None:
        """Pause a running parity check."""
        await self.api_client.pause_parity_check()

    async def async_resume_parity_check(self) -> None:
        """Resume a paused parity check."""
        await self.api_client.resume_parity_check()

    async def async_spin_up_disk(self, disk_id: str) -> None:
        """Spin up a disk."""
        await self.api_client.spin_up_disk(disk_id)

    async def async_spin_down_disk(self, disk_id: str) -> None:
        """Spin down a disk."""
        await self.api_client.spin_down_disk(disk_id)

    async def async_clear_disk_statistics(self, disk_id: str) -> None:
        """Clear read, write, and error statistics for an array disk."""
        await self.api_client.clear_array_disk_statistics(disk_id)
        await self.async_request_refresh()

    async def _async_update_data(self) -> UnraidStorageData:
        """
        Fetch storage data from Unraid server using library typed methods.

        Returns:
            UnraidStorageData containing array and shares data

        Raises:
            UpdateFailed: If update fails

        """
        try:
            # Phase 1: Required array data
            array = await self.api_client.typed_get_array()

            # Phase 2: Optional queries — run concurrently; each fails gracefully
            shares_result, parity_history, variables = await asyncio.gather(
                self._query_optional_shares(),
                self._query_optional_parity_history(),
                self._query_optional_operation_vars(),
            )
            self._optional_query_status["shares"] = shares_result is not None
            if shares_result is not None:
                self._cached_shares = shares_result

            # Log recovery if previously unavailable
            if self._previously_unavailable:
                _LOGGER.info(
                    "Connection restored to Unraid server %s (storage)",
                    self._server_name,
                )
                self._previously_unavailable = False

            return UnraidStorageData(
                array=array,
                shares=self._cached_shares,
                parity_history=parity_history,
                operation=ArrayOperation.from_snapshot(
                    variables, array.parityCheckStatus
                ),
            )

        except UnraidAuthenticationError as err:
            self._previously_unavailable = True
            _LOGGER.error("Storage data update failed: Authentication failed: %s", err)
            raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        # RuntimeError: catch aiohttp session-closed errors during HA shutdown
        except (UnraidConnectionError, UnraidTimeoutError, RuntimeError) as err:
            self._previously_unavailable = True
            raise UpdateFailedUnreachable(f"Connection error: {err}") from err
        except UnraidAPIError as err:
            self._previously_unavailable = True
            raise UpdateFailed(f"API error: {err}") from err


@dataclass
class UnraidInfraData:
    """Data class for infrastructure coordinator data (slow-changing)."""

    services: list[Service] = field(default_factory=list)
    registration: Registration | None = None
    cloud: Cloud | None = None
    connect: Connect | None = None
    remote_access: RemoteAccess | None = None
    vars: Vars | None = None
    installed_plugins: list[str] = field(default_factory=list)
    network: Network | None = None


class UnraidInfraCoordinator(TimestampDataUpdateCoordinator[UnraidInfraData]):
    """
    Coordinator for Unraid infrastructure data (polls every 15 minutes).

    Handles slow-changing data: services, registration, cloud/connect status,
    system variables, and plugins.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        api_client: UnraidClient,
        server_name: str,
        config_entry: ConfigEntry,
    ) -> None:
        """
        Initialize the infrastructure coordinator.

        Args:
            hass: Home Assistant instance
            api_client: Unraid API client (from unraid_api library)
            server_name: Server name for logging
            config_entry: The config entry for this coordinator

        """
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"{server_name} Infrastructure",
            update_interval=timedelta(seconds=INFRA_POLL_INTERVAL),
            config_entry=config_entry,
        )
        self.api_client = api_client
        self._server_name = server_name
        self._previously_unavailable = False

    async def _query_optional_services(self) -> list[Service]:
        """Query services status (fails gracefully)."""
        try:
            return await self.api_client.typed_get_services()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Services data not available: %s", err)
            return []

    async def _query_optional_registration(self) -> Registration | None:
        """Query registration info (fails gracefully)."""
        try:
            return await self.api_client.typed_get_registration()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Registration data not available: %s", err)
            return None

    async def _query_optional_cloud(self) -> Cloud | None:
        """Query Unraid Cloud connection (fails gracefully)."""
        try:
            return await self.api_client.typed_get_cloud()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Cloud data not available: %s", err)
            return None

    async def _query_optional_connect(self) -> Connect | None:
        """Query Unraid Connect plugin info (fails gracefully)."""
        try:
            return await self.api_client.typed_get_connect()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Connect data not available: %s", err)
            return None

    async def _query_optional_remote_access(self) -> RemoteAccess | None:
        """Query remote access config (fails gracefully)."""
        try:
            return await self.api_client.typed_get_remote_access()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Remote access data not available: %s", err)
            return None

    async def _query_optional_vars(self) -> Vars | None:
        """Query system variables (fails gracefully)."""
        try:
            return await self.api_client.typed_get_vars()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Vars data not available: %s", err)
            return None

    async def _query_installed_plugins(self) -> list[str]:
        """Query installed Unraid plugin filenames (fails gracefully)."""
        try:
            plugins = await self.api_client.get_installed_unraid_plugins()
            if not isinstance(plugins, list):
                return []
            return [str(plugin) for plugin in plugins if plugin is not None]
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Installed plugins data not available: %s", err)
            return []
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Installed plugins query failed: %s", err)
            return []

    async def _query_optional_network(self) -> Network | None:
        """Query network info (fails gracefully)."""
        try:
            return await self.api_client.typed_get_network()
        except UnraidAuthenticationError:
            raise
        except (UnraidAPIError, UnraidConnectionError, UnraidTimeoutError) as err:
            _LOGGER.debug("Network data not available: %s", err)
            return None

    async def _async_update_data(self) -> UnraidInfraData:
        """
        Fetch infrastructure data from Unraid server.

        Returns:
            UnraidInfraData containing services, registration, cloud, etc.

        Raises:
            UpdateFailed: If update fails

        """
        _LOGGER.debug("Starting infrastructure data update")
        try:
            # All sub-queries are optional — run all concurrently.
            # Nested gathers keep the result tuples fully typed (typeshed's
            # asyncio.gather overloads only cover up to six awaitables).
            (
                (services, registration, cloud, connect),
                (remote_access, vars_data, installed_plugins, network),
            ) = await asyncio.gather(
                asyncio.gather(
                    self._query_optional_services(),
                    self._query_optional_registration(),
                    self._query_optional_cloud(),
                    self._query_optional_connect(),
                ),
                asyncio.gather(
                    self._query_optional_remote_access(),
                    self._query_optional_vars(),
                    self._query_installed_plugins(),
                    self._query_optional_network(),
                ),
            )

            services = services or []
            installed_plugins = installed_plugins or []

            # Log recovery if previously unavailable
            if self._previously_unavailable:
                _LOGGER.info(
                    "Connection restored to Unraid server %s (infrastructure)",
                    self._server_name,
                )
                self._previously_unavailable = False

            _LOGGER.debug(
                "Infrastructure data update completed: %d services, %d installed "
                "plugins",
                len(services),
                len(installed_plugins),
            )

            return UnraidInfraData(
                services=services,
                registration=registration,
                cloud=cloud,
                connect=connect,
                remote_access=remote_access,
                vars=vars_data,
                installed_plugins=installed_plugins,
                network=network,
            )

        except UnraidAuthenticationError as err:
            self._previously_unavailable = True
            msg = f"Authentication failed: {err}"
            _LOGGER.error("Infrastructure data update failed: %s", msg)
            raise ConfigEntryAuthFailed(msg) from err
        # RuntimeError: catch aiohttp session-closed errors during HA shutdown
        except (UnraidConnectionError, UnraidTimeoutError, RuntimeError) as err:
            self._previously_unavailable = True
            raise UpdateFailedUnreachable(f"Connection error: {err}") from err
        except UnraidAPIError as err:
            self._previously_unavailable = True
            raise UpdateFailed(f"API error: {err}") from err
