"""Base entity classes for Unraid integration."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from unraid_api.models import ArrayDisk

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .coordinator import (
        UnraidInfraCoordinator,
        UnraidInfraData,
        UnraidStorageCoordinator,
        UnraidStorageData,
        UnraidSystemCoordinator,
        UnraidSystemData,
    )

# Union of all integration coordinators; PEP 695 type aliases are evaluated
# lazily, so referencing the TYPE_CHECKING-only names here is safe at runtime.
type UnraidCoordinator = (
    UnraidSystemCoordinator | UnraidStorageCoordinator | UnraidInfraCoordinator
)


def async_delegate_entity_id_changed(parent: Any, old_entity_id: str) -> None:
    """
    Run the parent's ``async_entity_id_changed``, when Home Assistant has one.

    Home Assistant 2026.11 changes an entity ID in place, but still removes and
    adds again an entity of a custom integration whose own class overrides an
    add or remove hook, unless that class also defines
    ``async_entity_id_changed``; Home Assistant 2027.11 drops that fallback.
    Such a class defines the hook and passes ``super()`` here, so Home
    Assistant's own bookkeeping (restore state, groups) still runs. Before
    2026.11 the parent has no hook to call.
    """
    if (hook := getattr(parent, "async_entity_id_changed", None)) is not None:
        hook(old_entity_id)


@dataclass(frozen=True, kw_only=True)
class UnraidEntityDescription(EntityDescription):
    """
    Describes an Unraid entity.

    Extends EntityDescription with availability and support checks.
    """

    available_fn: Callable[
        [UnraidSystemData | UnraidStorageData | UnraidInfraData], bool
    ] = lambda _: True
    """Function that returns whether entity is available based on coordinator data."""

    supported_fn: Callable[
        [UnraidSystemData | UnraidStorageData | UnraidInfraData], bool
    ] = lambda _: True
    """Function that returns whether entity is supported (used in async_setup_entry)."""


class UnraidBaseEntity[CoordinatorT: DataUpdateCoordinator[Any] = UnraidCoordinator](
    CoordinatorEntity[CoordinatorT]
):
    """
    Base entity for all Unraid entities.

    Generic over the coordinator type: subclasses parameterize with the
    specific coordinator they use (e.g. ``UnraidBaseEntity[UnraidSystemCoordinator]``)
    so ``self.coordinator`` is precisely typed. Unparameterized usage falls
    back to the union of all three coordinators.

    This base class provides:
    - Common DeviceInfo generation
    - Unique ID construction
    - Availability based on coordinator update success
    - Entity naming with _attr_has_entity_name = True

    Subclasses should call super().__init__() with all required parameters
    and implement their specific state/value properties.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CoordinatorT,
        server_uuid: str,
        server_name: str,
        resource_id: str,
        name: str | None,
        server_info: dict[str, Any] | None = None,
    ) -> None:
        """
        Initialize the Unraid base entity.

        Args:
            coordinator: The data update coordinator
            server_uuid: Unique identifier for the Unraid server
            server_name: Friendly name of the server
            resource_id: Resource-specific identifier for unique_id construction
            name: Display name for the entity (None to let HA resolve via translations)
            server_info: Optional dict containing device info fields:
                - manufacturer: Device manufacturer
                - model: Device model
                - serial_number: Device serial number
                - sw_version: Software version
                - hw_version: Hardware version
                - configuration_url: URL to device configuration

        """
        super().__init__(coordinator)

        self._server_uuid = server_uuid
        self._server_name = server_name

        # Construct stable unique_id: {server_uuid}_{resource_id}
        self._attr_unique_id = f"{server_uuid}_{resource_id}"

        # Only set _attr_name if no translation_key is defined on the class
        # and a name was explicitly provided. When translation_key is set,
        # the name comes from strings.json (HA Core i18n pattern).
        # Setting _attr_name would override translations.
        if name is not None and not getattr(self, "_attr_translation_key", None):
            self._attr_name = name

        # Build DeviceInfo using HA's DeviceInfo class
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, server_uuid)},
            name=server_name,
            manufacturer=server_info.get("manufacturer") if server_info else None,
            model=server_info.get("model") if server_info else None,
            serial_number=server_info.get("serial_number") if server_info else None,
            sw_version=server_info.get("sw_version") if server_info else None,
            hw_version=server_info.get("hw_version") if server_info else None,
            configuration_url=(
                server_info.get("configuration_url") if server_info else None
            ),
        )

    @property
    def available(self) -> bool:
        """Return whether entity is available based on coordinator update success."""
        return self.coordinator.last_update_success


class UnraidEntity[CoordinatorT: DataUpdateCoordinator[Any] = UnraidCoordinator](
    UnraidBaseEntity[CoordinatorT]
):
    """
    Unraid entity with entity description support.

    Use this class when you want to use EntityDescription dataclasses
    for entity configuration. The entity_description is accessible
    for availability and support checks.
    """

    entity_description: UnraidEntityDescription

    def __init__(
        self,
        coordinator: CoordinatorT,
        entity_description: UnraidEntityDescription,
        server_uuid: str,
        server_name: str,
        server_info: dict[str, Any] | None = None,
    ) -> None:
        """
        Initialize entity with description.

        Args:
            coordinator: The data update coordinator
            entity_description: Entity description with configuration
            server_uuid: Unique identifier for the Unraid server
            server_name: Friendly name of the server
            server_info: Optional dict containing device info fields

        """
        # Get name from description, falling back to key.
        # If the description has a translation_key, pass None so the base
        # class doesn't set _attr_name (letting HA resolve via strings.json).
        entity_name: str | None = entity_description.key
        if entity_description.translation_key:
            entity_name = None
        elif entity_description.name is not None:
            entity_name = str(entity_description.name)

        super().__init__(
            coordinator=coordinator,
            server_uuid=server_uuid,
            server_name=server_name,
            resource_id=entity_description.key,
            name=entity_name,
            server_info=server_info,
        )
        self.entity_description = entity_description

    @property
    def available(self) -> bool:
        """Return availability based on coordinator and entity description."""
        if not self.coordinator.last_update_success:
            return False
        if self.coordinator.data is None:
            return False
        return self.entity_description.available_fn(self.coordinator.data)


type _EntityToken = tuple[str, Any]


class _RegistryKey(NamedTuple):
    """Entity registry lookup tuple for a disabled entity."""

    domain: str
    platform: str
    unique_id: str


class _TrackedEntity(NamedTuple):
    """Identity of one registered entity instance within a resource."""

    key: str
    token: _EntityToken
    sentinel: object


class _AddedRecord(NamedTuple):
    """Rollback record for an entity added during one sync pass."""

    entity: _TrackedEntity
    was_rediscover: bool


def _entity_token(entity: Any, index: int) -> _EntityToken:
    """Return a stable per-entity identity token within a resource."""
    uid = getattr(entity, "unique_id", None)
    return ("uid", uid) if uid is not None else ("index", index)


class _UnraidDynamicResourceTracker[ResourceT]:
    """Track dynamic resource entities across coordinator refreshes and removals."""

    def __init__(
        self,
        *,
        coordinator: UnraidCoordinator,
        async_add_entities: Callable[[list[Any]], None],
        get_resources: Callable[[], list[ResourceT]],
        get_key: Callable[[ResourceT], str],
        create_entities: Callable[[ResourceT], list[Any]],
    ) -> None:
        self._coordinator = coordinator
        self._async_add_entities = async_add_entities
        self._get_resources = get_resources
        self._get_key = get_key
        self._create_entities = create_entities
        self._known: dict[str, dict[_EntityToken, object]] = {}
        self._rediscover: set[str] = set()
        self._disabled_tracked: dict[_RegistryKey, _TrackedEntity] = {}

    def _forget_entity(self, tracked: _TrackedEntity) -> None:
        key_map = self._known.get(tracked.key)
        if key_map is None or key_map.get(tracked.token) is not tracked.sentinel:
            return
        del key_map[tracked.token]
        if key_map:
            self._rediscover.add(tracked.key)
        else:
            del self._known[tracked.key]
            self._rediscover.discard(tracked.key)

    def _make_remove_callback(
        self, tracked: _TrackedEntity, entity: Any
    ) -> Callable[[], None]:
        def _on_entity_remove() -> None:
            reg_entry = getattr(entity, "registry_entry", None)
            if reg_entry is not None and getattr(reg_entry, "disabled", False):
                domain = getattr(reg_entry, "domain", None)
                platform = getattr(reg_entry, "platform", None)
                unique_id = getattr(reg_entry, "unique_id", None)
                if (
                    isinstance(domain, str)
                    and isinstance(platform, str)
                    and isinstance(unique_id, str)
                ):
                    self._disabled_tracked[
                        _RegistryKey(domain, platform, unique_id)
                    ] = tracked
                return
            self._forget_entity(tracked)

        return _on_entity_remove

    def _prune_removed_disabled_entities(self) -> None:
        if not self._disabled_tracked:
            return
        hass = getattr(self._coordinator, "hass", None)
        if hass is None or not isinstance(getattr(hass, "data", None), dict):
            return
        ent_reg = er.async_get(hass)
        for reg_key, tracked in tuple(self._disabled_tracked.items()):
            if ent_reg.async_get_entity_id(*reg_key) is None:
                self._disabled_tracked.pop(reg_key, None)
                self._forget_entity(tracked)

    def _collect_for_resource(
        self,
        key: str,
        resource: ResourceT,
        added_records: list[_AddedRecord],
    ) -> list[Any]:
        entities = self._create_entities(resource)
        if not entities:
            return []

        existing = self._known.get(key)
        was_rediscover = key in self._rediscover
        key_map = existing if existing is not None else {}
        new_entities: list[Any] = []

        for idx, entity in enumerate(entities):
            token = _entity_token(entity, idx)
            if token in key_map:
                continue
            sentinel = object()
            key_map[token] = sentinel
            tracked = _TrackedEntity(key, token, sentinel)
            added_records.append(_AddedRecord(tracked, was_rediscover))
            on_remove = getattr(entity, "async_on_remove", None)
            if callable(on_remove):
                on_remove(self._make_remove_callback(tracked, entity))
            new_entities.append(entity)

        if existing is None and key_map:
            self._known[key] = key_map
        self._rediscover.discard(key)
        return new_entities

    def sync(self) -> None:
        """Synchronize entities for live resources with the coordinator."""
        # Runs as a coordinator listener on every refresh — a malformed
        # resource must not break listener notification for the whole update.
        added_records: list[_AddedRecord] = []
        try:
            self._prune_removed_disabled_entities()
            seen_keys: set[str] = set()
            new_entities: list[Any] = []
            for resource in self._get_resources():
                key = self._get_key(resource)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                if key in self._known and key not in self._rediscover:
                    continue
                new_entities.extend(
                    self._collect_for_resource(key, resource, added_records)
                )

            if new_entities:
                self._async_add_entities(new_entities)
        except Exception:
            for record in added_records:
                self._forget_entity(record.entity)
                if record.was_rediscover and record.entity.key in self._known:
                    self._rediscover.add(record.entity.key)
            _LOGGER.exception("Failed to sync dynamically discovered entities")

    def clear(self) -> None:
        """Clear tracked resource state on listener removal."""
        self._known.clear()
        self._rediscover.clear()
        self._disabled_tracked.clear()


def async_add_dynamic_resource_entities[ResourceT](
    *,
    coordinator: UnraidCoordinator,
    async_add_entities: Callable[[list[Any]], None],
    get_resources: Callable[[], list[ResourceT]],
    get_key: Callable[[ResourceT], str],
    create_entities: Callable[[ResourceT], list[Any]],
) -> Callable[[], None]:
    """
    Create entities for resources present now and any discovered later.

    Tracks resources by a stable key (e.g. container/VM name or disk/interface
    ID) and adds entities for new ones on every coordinator refresh, so
    resources that appear after setup (or return after their entities were
    removed from Home Assistant) get entities without an integration reload.

    Entity removal is tracked via ``Entity.async_on_remove`` rather than
    resource absence alone, preserving cleanup grace periods and retained
    telemetry entities. Disabled entities remain tracked until deleted from the
    entity registry so they do not trigger repeated add attempts.

    Returns the listener-removal callable from the coordinator; platform
    setup should pass it to ``entry.async_on_unload``.
    """
    tracker = _UnraidDynamicResourceTracker(
        coordinator=coordinator,
        async_add_entities=async_add_entities,
        get_resources=get_resources,
        get_key=get_key,
        create_entities=create_entities,
    )
    tracker.sync()
    unsubscribe = coordinator.async_add_listener(tracker.sync)

    def _remove_listener() -> None:
        unsubscribe()
        tracker.clear()

    return _remove_listener


def deduplicate_disks(
    *disk_sources: Iterable[ArrayDisk | None] | ArrayDisk | None,
) -> list[ArrayDisk]:
    """
    Deduplicate disks by their unique ID, preserving first-occurrence order.

    Accepts multiple disk collections or individual disk objects (such as
    data.boot). Filters out None values, disks with missing or non-string IDs,
    and subsequent occurrences of any already-seen disk ID.
    """
    seen_ids: set[str] = set()
    unique_disks: list[ArrayDisk] = []

    for source in disk_sources:
        if source is None:
            continue
        items: Iterable[Any]
        if isinstance(source, ArrayDisk) or isinstance(
            getattr(source, "id", None), str
        ):
            items = [source]
        elif isinstance(source, Iterable) and not isinstance(source, (str, bytes)):
            items = source
        else:
            items = [source]
        for disk in items:
            if disk is None:
                continue
            disk_id = getattr(disk, "id", None)
            if not isinstance(disk_id, str) or not disk_id:
                continue
            if disk_id in seen_ids:
                continue
            seen_ids.add(disk_id)
            unique_disks.append(disk)

    return unique_disks
