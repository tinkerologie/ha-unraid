"""Constants for the Unraid integration."""

from __future__ import annotations

import re
from typing import Final

# =============================================================================
# Library State Constants (for reuse across modules)
# =============================================================================
from unraid_api.const import (
    ARRAY_STATE_STARTED,
    ARRAY_STATE_STOPPED,
    CONTAINER_STATE_EXITED,
    CONTAINER_STATE_PAUSED,
    CONTAINER_STATE_RUNNING,
    VM_STATE_IDLE,
    VM_STATE_PAUSED,
    VM_STATE_RUNNING,
    VM_STATE_SHUT_OFF,
)

# =============================================================================
# Library Exception Imports (for reuse across modules)
# =============================================================================
from unraid_api.exceptions import (
    UnraidAPIError,
    UnraidAuthenticationError,
    UnraidConnectionError,
    UnraidTimeoutError,
)

__all__ = [
    "ARRAY_STATE_STARTED",
    "ARRAY_STATE_STOPPED",
    "CONTAINER_STATE_EXITED",
    "CONTAINER_STATE_PAUSED",
    "CONTAINER_STATE_RUNNING",
    "MONITORABLE_INTERFACE_RE",
    "VM_STATE_IDLE",
    "VM_STATE_PAUSED",
    "VM_STATE_RUNNING",
    "VM_STATE_SHUT_OFF",
    "UnraidAPIError",
    "UnraidAuthenticationError",
    "UnraidConnectionError",
    "UnraidTimeoutError",
    "is_monitorable_interface",
]

# =============================================================================
# Integration Info
# =============================================================================
DOMAIN: Final = "unraid"
MANUFACTURER: Final = "Lime Technology"

# Known placeholder UUIDs from AMI/OEM firmware that are not truly unique.
# These are common on mini PCs and certain OEM boards.
# IMPORTANT: All entries must be lowercase (compared via uuid.lower()).
PLACEHOLDER_UUIDS: Final = frozenset(
    {
        "03000200-0400-0500-0006-000700080009",
    }
)


def is_placeholder_uuid(uuid: str | None) -> bool:
    """Return True if *uuid* is a known non-unique placeholder SMBIOS UUID."""
    return uuid is not None and uuid.lower() in PLACEHOLDER_UUIDS


# =============================================================================
# Configuration Keys
# =============================================================================
CONF_IGNORE_SSL: Final = "ignore_ssl"
CONF_UPS_CAPACITY_VA: Final = "ups_capacity_va"
CONF_UPS_NOMINAL_POWER: Final = "ups_nominal_power"
CONF_ENABLE_DOCKER_MONITORING: Final = "enable_docker_monitoring"
CONF_ENABLE_CONTAINER_UPDATES: Final = "enable_container_updates"
CONF_ENABLE_VM_MONITORING: Final = "enable_vm_monitoring"
CONF_ENABLE_UPS_MONITORING: Final = "enable_ups_monitoring"

# =============================================================================
# Default Values
# =============================================================================
DEFAULT_PORT: Final = 80  # HTTP port for Unraid GraphQL API
DEFAULT_UPS_CAPACITY_VA: Final = 0  # 0 = informational only
DEFAULT_UPS_NOMINAL_POWER: Final = 0  # 0 = disabled, user must set for UPS Power sensor
DEFAULT_ENABLE_DOCKER_MONITORING: Final = True  # create per-container Docker entities
DEFAULT_ENABLE_CONTAINER_UPDATES: Final = True  # create container update entities
DEFAULT_ENABLE_VM_MONITORING: Final = True  # create per-VM entities
DEFAULT_ENABLE_UPS_MONITORING: Final = True  # query UPS devices, create UPS entities

# Docker update dialog text uses only cached, currently installed image metadata.
DOCKER_UPDATE_SUMMARY: Final = (
    "A new image is available for this container. The Unraid API does "
    "not provide detailed release notes; use the link for more information."
)
DOCKER_UPDATE_SUMMARY_NO_LINK: Final = (
    "A new image is available for this container. The Unraid API does "
    "not provide detailed release notes."
)
DOCKER_UPDATE_NOTES: Final = (
    "**Image:** {image}\n\n"
    "**Installed tag:** {tag}\n\n"
    "**Update status:** {status}\n\n"
    "The Unraid API does not supply a target version or a changelog. "
    "The installed image tag may be mutable. Available links provide general "
    "project information.\n"
)
DOCKER_UPDATE_NOTE_LINKS: Final = (
    ("projectUrl", "Project"),
    ("registryUrl", "Registry"),
    ("supportUrl", "Support"),
)
DOCKER_UPDATE_NO_UPDATE: Final = "No update reported"
DOCKER_UPDATE_UNKNOWN: Final = "Unknown"
DOCKER_UPDATE_UNAVAILABLE: Final = "Unavailable"
DOCKER_UPDATE_STATUS_UNKNOWN: Final = "UNKNOWN"

# =============================================================================
# Polling Intervals (fixed per HA Core guidelines - not user-configurable)
# Users can use homeassistant.update_entity service for custom refresh rates
# =============================================================================
SYSTEM_POLL_INTERVAL: Final = 30  # seconds - system metrics, VMs, UPS, notifications
STORAGE_POLL_INTERVAL: Final = 300  # seconds (5 minutes) - array, disks, SMART
INFRA_POLL_INTERVAL: Final = 900  # seconds (15 minutes) - services, registration, cloud
# Docker container listing is comparatively expensive on the Unraid server
# (image-update checks and writable-layer size computation), so it is polled at
# a slower cadence than the rest of the 30s system data to reduce periodic CPU
# spikes on the server. Container control actions still refresh on demand via
# UnraidSystemCoordinator.async_request_docker_refresh().
DOCKER_POLL_INTERVAL: Final = 60  # seconds - Docker container list
# On a server with no UPS daemon (for example apcupsd off, NUT used instead),
# each upsDevices query fails and the Unraid API logs an error with a stack
# trace. After this number of consecutive failures with no UPS seen yet, the
# UPS query runs every UPS_BACKOFF_INTERVAL instead of on each system poll.
UPS_BACKOFF_FAILURE_THRESHOLD: Final = 3
UPS_BACKOFF_INTERVAL: Final = INFRA_POLL_INTERVAL  # seconds - UPS retry cadence

# =============================================================================
# WebSocket Subscription Constants
# =============================================================================
WS_INITIAL_RETRY_DELAY: Final = 5  # seconds
WS_MAX_RETRY_DELAY: Final = 300  # seconds (5 minutes)
WS_RETRY_BACKOFF_FACTOR: Final = 2.0
# Leading-edge debounce: first WS event triggers refresh, subsequent events
# within this window are suppressed to prevent refresh storms.
WS_REFRESH_DEBOUNCE_SECONDS: Final = 10  # seconds

# =============================================================================
# Repair Issue IDs
# =============================================================================
# Authentication failures are reported by Home Assistant's own reauth issue.
# These IDs only find issues raised before #420 (the shared one before #394)
# so they can be deleted.
LEGACY_REPAIR_AUTH_FAILED: Final = "auth_failed"


def legacy_auth_failed_issue_id(entry_id: str) -> str:
    """Return the ID of a config entry's pre-#420 authentication repair issue."""
    return f"{LEGACY_REPAIR_AUTH_FAILED}_{entry_id}"


LEGACY_REPAIR_DOCKER_STATS_STALLED: Final = "docker_stats_stalled"


def docker_stats_stalled_issue_id(entry_id: str) -> str:
    """Return the ID of a config entry's retired Docker statistics repair issue."""
    return f"{LEGACY_REPAIR_DOCKER_STATS_STALLED}_{entry_id}"


# =============================================================================
# Network Interface Filters
# =============================================================================
# Only physical NICs, bonds, and user-configured bridges get entities —
# Unraid names these ethN, bondN, brN/wlanN (plus VLAN sub-interfaces like
# br0.5). Everything else is auto-generated plumbing that churns constantly
# and carries no dashboard value: per-container veth pairs, VM vnet/tap
# devices, loopback, and Docker/libvirt-created bridges and shims
# (br-<hash>, docker0, shim-br0, virbr0).
MONITORABLE_INTERFACE_RE: Final = re.compile(r"^(?:eth|bond|br|wlan)\d+(?:\.\d+)?$")


def is_monitorable_interface(name: str | None) -> bool:
    """Return True if the interface should get entities."""
    if not name:
        return False
    return MONITORABLE_INTERFACE_RE.match(name) is not None
