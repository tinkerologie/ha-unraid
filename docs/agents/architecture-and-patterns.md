# Architecture, Patterns, Testing, and Releases

Read this reference when implementing entities, coordinators, config flows,
tests, or releases in `ha-unraid`.

## Architecture

### Data Flow

```text
Entities ──▶ Coordinator ──▶ UnraidClient (unraid-api) ──▶ Unraid Server (GraphQL)
   ▲              │ ▲
   └──────────────┘ └── UnraidWebSocketManager (GraphQL subscriptions push
     (coordinator.data)   container stats / UPS updates into the coordinators)
```

### Triple Coordinator Pattern

Three `DataUpdateCoordinator` subclasses poll at fixed intervals, as required by
Home Assistant Core guidelines. Call `homeassistant.update_entity` for an
on-demand refresh.

| Coordinator                | Interval | Data                                                                     |
| -------------------------- | -------- | ------------------------------------------------------------------------ |
| `UnraidSystemCoordinator`  | 30s      | Server info, CPU/RAM metrics, Docker containers, VMs, UPS, notifications |
| `UnraidStorageCoordinator` | 5min     | Array state, disks, parity, shares, capacity                             |
| `UnraidInfraCoordinator`   | 15min    | Services, registration, cloud, remote access, plugins                    |

### Runtime Data

```python
@dataclass
class UnraidRuntimeData:
    api_client: UnraidClient
    system_coordinator: UnraidSystemCoordinator
    storage_coordinator: UnraidStorageCoordinator
    infra_coordinator: UnraidInfraCoordinator
    websocket_manager: UnraidWebSocketManager
    server_info: dict


type UnraidConfigEntry = ConfigEntry[UnraidRuntimeData]
```

Access in platform setup: `entry.runtime_data.system_coordinator`, etc.

### Server Identity (`server_info["uuid"]`)

`server_info["uuid"]` is the only source of the `{server_uuid}` prefix.
Use it in entity unique IDs, the server device identifier `(DOMAIN, server_uuid)`,
`cleanup.py`, `async_remove_config_entry_device`, and diagnostics.
`async_setup_entry` calls `_resolve_server_identity()` once:

- Real UUID → the raw API UUID.
- Placeholder SMBIOS UUID (`is_placeholder_uuid()` in `const.py`) with
  `entry.unique_id` starting with `{uuid}_` (#166, #183, #351) → `entry.unique_id`.
- Anything else (host fallback, no unique ID, legacy raw-placeholder unique ID)
  → the raw API UUID.

Do not build registry keys from `ServerInfo.uuid` or `coordinator.data.info.uuid`.
`_async_migrate_registry_identity()` re-keys existing registry records before
platforms load and can repeat safely. See `docs/development/DECISIONS.md`.

### Data Classes

Each coordinator returns a typed dataclass:

- `UnraidSystemData` — `info`, `metrics`, `containers`, `vms`, `ups_devices`,
  `ups_configuration`, `network_metrics`, `notification_overview`
- `UnraidStorageData` — `array`, `shares`, `parity_history` (+ convenience
  properties: `array_state`, `capacity`, `parity_status`, `boot`, `disks`,
  `parities`, `caches`)
- `UnraidInfraData` — `services`, `registration`, `cloud`, `remote_access`,
  `plugins`, `vars`

## Code Style & Conventions

### General

- Line length is 88 characters (ruff formatter). Ruff runs rules `E`, `W`, `F`,
  `I`, `C`, `B`, and `UP` for Python 3.14 (`pyproject.toml`).
- Include `from __future__ import annotations` in each Python module.
- Type-hint all public functions and guard import-only types with `TYPE_CHECKING`.
- Logging: `_LOGGER = logging.getLogger(__name__)` — `.debug()` for data updates,
  `.info()` for lifecycle, `.warning()` for user-visible issues, `.error()` for
  failures.
- Define constants in `const.py` with `Final` annotations. Prefer f-strings.

### Entity Pattern

Hierarchy: `CoordinatorEntity` → `UnraidBaseEntity` (device info, unique ID,
availability) → `UnraidEntity` (`EntityDescription` support). Platform MRO:
`PlatformEntity, UnraidBaseEntity` (for example, `SensorEntity, UnraidBaseEntity`).

- `_attr_has_entity_name = True` (set on `UnraidBaseEntity`).
- Set `_attr_translation_key = "..."` for translated names through `strings.json`.
  Match icon patterns in `icons.json`.
- Unique ID format: `{server_uuid}_{resource_id}` using `server_info["uuid"]`.
- Use typed coordinator data access (`data: UnraidSystemData | None = self.coordinator.data`).
  Handle `None` gracefully.
- Use `@property` for `native_value`, `is_on`, and `extra_state_attributes`.
- Per-resource entities (disks, containers, VMs) store `_disk_id` / `_container_id`
  and implement a `_get_disk()` / `_get_container()` helper.

### Coordinator Pattern

- Extend `DataUpdateCoordinator[UnraidXxxData]` and pass `config_entry=entry`
  to `super().__init__()`.
- Authentication errors → `raise ConfigEntryAuthFailed`.
- Connection/timeout errors → `raise UpdateFailed` / `UpdateFailedUnreachable`.
- Optional services (Docker, VMs, UPS, network) → fail gracefully with
  `_LOGGER.debug()`, return `None` to preserve cached data.
- Log recovery when connection is restored after a previous failure.

### Config Flow

- Steps: `user` → `reauth_confirm` → `reconfigure`.
- SSL auto-detection: try HTTPS first, fall back to HTTP on `UnraidSSLError`.
- Compare the API version from `get_server_info()` against `MIN_API_VERSION`.
  The integration requires GraphQL API `v4.31.1+` and has no Unraid OS version
  requirement.
- Options flow: `OptionsFlowWithReload` for monitoring and UPS settings.
- Derive config entry unique ID from `api_client.get_server_info()` UUID, using
  `{uuid}_{hostname}` for placeholder SMBIOS UUIDs, or host if UUID is absent.
- Use `_get_reauth_entry()` / `_get_reconfigure_entry()` with
  `async_update_reload_and_abort()` (do not combine with an update listener).
- HA 2026.10+ supplies translations for shared abort reasons (`already_configured`,
  `reauth_successful`).

### Error Handling & Models

- Use HA translation keys for user-facing errors (`translation_domain=DOMAIN`,
  `translation_key="..."`, `translation_placeholders={...}`).
- Wrap API errors in `HomeAssistantError` for entity actions (switches, buttons).
- Raise `ConfigEntryAuthFailed` for a rejected API key. Home Assistant starts
  reauthentication and creates the repair issue, so do not create a second issue.
- Create repair issues only for user-actionable problems that HA does not report,
  and clear them when resolved.
- All API data arrives as Pydantic v2 models from `unraid-api` (`extra="ignore"`).
  Compare API enum values case-insensitively with `.upper()`.

## Testing

### Setup

```bash
uv pip install -e ".[dev]"
# or
./script/setup
```

The `test` extra pins Home Assistant separately from the runtime minimum. To
update the test baseline, update the HA test pin and `pytest-homeassistant`
together, run `uv lock`, and run all tests. `script/setup/bootstrap` removes
the retired plugin. Do not install both plugins in the same environment.
Bootstrap, upgrade, develop, and automatic test setup refuse to downgrade a
newer installed HA to the test pin (use a separate venv in that case).

### Patterns

- Use `pytest-homeassistant` (`pytest_homeassistant.common`) and `pytest-asyncio`
  (`asyncio_mode = "auto"`).
- Mock `UnraidClient` methods, not HTTP or `aiohttp` transport calls.
  `script/check_api_boundary.py` enforces this boundary. Only
  `tests/test_config_flow.py` tests `aiohttp` exceptions.
- Test both happy paths and error scenarios (auth failure, connection loss,
  missing optional data).
- Test registry behavior against real `hass` registries (`er.async_get(hass)`,
  `dr.async_get(hass)`) with `MockConfigEntry.add_to_hass(hass)`. Do not mock
  the registries.
- Use `hass.config_entries.async_setup(entry.entry_id)` in full integration
  tests. Patch `async_register_frontend` and `UnraidWebSocketManager`.
- Deprecated Core APIs raise `RuntimeError` in tests. Fix the integration code
  if any deprecation check fires (see `docs/agents/ha-api-currency.md`).

### Running Tests

```bash
pytest                           # All tests with coverage
pytest tests/test_sensor.py      # Single module
pytest -k "test_cpu"             # Pattern match
pytest --no-cov                  # Skip coverage for speed
```

## Releases

The release workflow starts when a `manifest.json` version change reaches `main`
and `CHANGELOG.md` has a matching `## [VERSION]` section. In one run,
`release.yml` creates the `vVERSION` tag, builds `unraid.zip` via
`script/build_release.py --tag vVERSION`, writes and attests `SHA256SUMS`, and
publishes the release.

`hacs.json` sets `zip_release: true` and `filename: "unraid.zip"`. Test locally:

```bash
python3 script/build_release.py --tag v$(jq -r .version custom_components/unraid/manifest.json)
```

## Debugging & Quality Scale

```yaml
# configuration.yaml
logger:
  default: info
  logs:
    custom_components.unraid: debug
    unraid_api: debug
```

Diagnostics: Settings > Devices & Services > Unraid > (...) > Download diagnostics.

The integration targets **Platinum** on the
[HA Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).
Track each rule in `custom_components/unraid/quality_scale.yaml`. Silver
`test-coverage` is >=95% per module. Check `quality_scale.yaml` manually since
Hassfest checks it for Core integrations only.
