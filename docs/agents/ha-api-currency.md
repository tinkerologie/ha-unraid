# Home Assistant API Currency & Deprecation Policy

Read this reference before changing registries, config flows, device info,
entity lifecycle hooks, units, diagnostics, or frontend components.

## Deprecated or Removed Core APIs (2026.10+)

Use current Core APIs. CI tests run on the current HA release, and many legacy
APIs raise `RuntimeError` through `report_usage`.

| Do not use | Use instead | Since |
| --- | --- | --- |
| `hass.data[DOMAIN]` for runtime state | `entry.runtime_data` (`UnraidRuntimeData`) | 2024.4 |
| `async_forward_entry_setup` (singular) | `async_forward_entry_setups(entry, PLATFORMS)` | removed 2025.6 |
| `OptionsFlowWithConfigEntry`, setting `OptionsFlow.config_entry` | `OptionsFlowWithReload` / `OptionsFlow` (read-only `self.config_entry`) | 2025.12 |
| `DataUpdateCoordinator(...)` without `config_entry=` | always pass `config_entry=entry` | 2025.x |
| `dr.async_get_device(identifiers=...)` | `async_get_device_by_identifier((DOMAIN, id), entry.entry_id)` | 2026.8 (removed 2027.8) |
| `DeviceEntry.config_entries`, `primary_config_entry` | `DeviceEntry.config_entry_id` (a device has one entry) | 2026.8 / reports 2026.10 |
| `async_update_device(add_config_entry_id= / remove_config_entry_id= / merge_identifiers=)` | `new_config_entry_id=`, `new_identifiers=` | 2026.8 |
| `DeviceInfo(via_device=...)` | `via_device_id=` | 2026.8 |
| Mapping construction or dictionary operations on `DeviceInfo` (`[]`, `.get()`, `.update()`, `.copy()`, iteration, `\|`, truthiness) | Construct with keyword arguments. Use attributes for fields. Compare complete `DeviceInfo(...)` objects in tests for older HA versions. | Dataclass from 2026.11. Dictionary support will end later. |
| `DeviceInfo` fields `created_at`, `modified_at`, `default_manufacturer`, `default_model`, `default_name` | Use `manufacturer`, `model`, `name`. Let HA set registry timestamps. | removed 2027.9 |
| Returning `False` from `async_migrate_entry` | raise `ConfigEntryNotReady` / `ConfigEntryError` | 2026.10 |
| `CONCENTRATION_*` constants, or `PERCENTAGE` as a unit | `UnitOfDensity`, `UnitOfRatio.PERCENTAGE` | 2026.7 |
| `FlowHandler.show_advanced_options` | remove the check (always true) | 2026.6 (removed 2027.6) |
| Entity IDs whose domain differs from the platform | matching domain | 2026.4 (stops 2027.5) |
| `RestoreStateData.last_states` | `async_get_stored_state` | 2026.11 |
| `import voluptuous as vol` | `import probatio as vol` (HA 2026.9+). The `voluptuous` name is a `sys.modules` alias. Do not install the package. | 2026.9 |
| `data_entry_flow.FlowResult` as a step return type | `ConfigFlowResult` (`RepairsFlowResult` for any repair flow) | 2024.x |
| `"%"`, `"GiB"` and other unit string literals | `UnitOfRatio.PERCENTAGE`, `UnitOfInformation.GIBIBYTES`, ... | 2026.7 |
| `UNDEFINED`, `UndefinedType` from `homeassistant.helpers.typing` | `Undefined` (2026.12+) or `isinstance(..., str)` when supporting 2026.9+ | 2026.12 |
| `ha-list`, `ha-list-item`, `ha-check-list-item`, `ha-radio-list-item`, `ha-md-list`, `ha-formfield`, `--mdc-list-*`, `--mdc-typography-*` in frontend cards | `ha-list-base` / `ha-list-item-base` / `ha-list-item-button` / `ha-list-selectable` and `--ha-font-*` / `--ha-list-*` tokens | removed 2026.11–2026.12 |
| `homeassistant.components.http.server.StaticPathConfig` | `homeassistant.components.http.StaticPathConfig` | canonical export |

## Home Assistant 2026.11 and 2026.12 Follow-ups

Keep these requirements when changing the affected areas (#394, #457, #479):

- An entity class that overrides `async_added_to_hass`, `async_will_remove_from_hass`,
  or `async_prepare_to_add_to_hass` must also define `async_entity_id_changed`
  that calls `async_delegate_entity_id_changed(super(), old_entity_id)`
  (`entity.py`). Otherwise 2026.11 removes and re-adds it on an entity ID change,
  and 2027.11 drops that fallback. `tests/test_entity.py` fails on a class that
  misses it.
- Include the entry ID in a repair issue that applies to one config entry.
  `async_setup` clears retired authentication and Docker statistics repairs,
  including those for disabled entries. `async_remove_entry` clears repairs
  for the removed entry.
- `manifest.json` defines `categories` (`computers_network.nas_servers`),
  `connectivity` (`network`), `integration_type` (`device`), and `loggers`
  (`unraid_api`). Validate locally with `HA_VERSION=2026.12.2` or later.
- `diagnostics.py` defines `TO_REDACT` and `ISSUE_KEYS_TO_REDACT` (used by Home
  Assistant 2027.1+ to redact persistent repair issue data in diagnostics).
- Coordinators raise `UpdateFailedUnreachable` (with `UpdateFailed` fallback on
  2026.9–2026.11) on unreachable server errors so Home Assistant 2026.12+ logs
  outages once at info level.
- Each `async_show_form`, `async_show_menu`, and `async_show_progress` passes
  `step_id` (required from 2027.5).
- Config flows strip host and API key values before saving, validate non-empty
  credentials in reauth, and mask `CONF_API_KEY` inputs with
  `TextSelectorType.PASSWORD`.

Continue to use these APIs:

- Configuration and errors: `cv.config_entry_only_config_schema`, `ConfigType`,
  `UpdateFailed(retry_after=...)`, `ServiceValidationError`, and `ir.async_create_issue`.
- Entities: frozen `EntityDescription` dataclasses, `async_prepare_to_add_to_hass`
  (2026.10), and `async_entity_id_changed` (2026.11).
- Registry migrations: `er.async_migrate_entries` and
  `async_update_entity(new_unique_id=...)`. Check for conflicts with
  `async_get_entity_id` before the update. A conflict raises `ValueError`.

Check this month's posts before changing registries, config flows, or device
information. See the [Home Assistant developer blog](https://developers.home-assistant.io/blog/).

## Deprecation Checks (#391)

All deprecation checks must pass:

- `pyproject.toml` `filterwarnings` turns `DeprecationWarning` and
  `PendingDeprecationWarning` raised from `custom_components.unraid` into errors.
- The autouse `deprecation_report_guard` fixture starts before `hass` and stops
  after it. It fails a test if Home Assistant logs any of these reports:
  - Frame helper: `Detected that custom integration 'unraid' …`
  - Deprecation helpers: `The deprecated … was <verb> from unraid.`
  - Deprecated entity class member (HA 2026.11+):
    `custom_components.unraid.<module>::<Class> provides the deprecated <name>, …`
- Class-definition reports fire at import time, before any fixture, so
  `tests/test_deprecation_currency.py` also runs `python3 script/ha_next.py import-check`
  in a fresh interpreter. Keep the three patterns in `tests/conftest.py` and
  `script/ha_next.py` identical (a test enforces it).
- When a check fires, fix the integration code. Keep the filter, patterns, and
  guard in effect. A test that emits a report on purpose takes
  `deprecation_report_guard` and clears it.
- After deploying to a live Home Assistant, search its log for
  `Detected that custom integration 'unraid'` and for `custom_components.unraid`
  warnings. Correct both types of report before you open a PR.

## Watching Upcoming Home Assistant Releases

Two non-blocking scheduled workflows (both with `workflow_dispatch`) warn before
a Home Assistant release breaks the integration:

- **`HA Next`** (`ha-next.yml`) checks two channels each week.
  The `script/ha_next.py resolve` command selects both targets.
  The `pypi` channel uses the latest exact `homeassistant` version, including beta
  releases. Do not use `--prerelease allow`.
  The `dev` channel uses `git ls-remote` to pin Core's `dev` branch to one commit.
  The installation and Hassfest use the same Core target.

  For each channel, the job runs the import check, the full pytest suite, and
  `script/hassfest`. It uses the official test plugin from the applicable Core
  commit. All five results must pass, including pytest.
  On `main`, the job identifies each channel issue by its
  `<!-- ha-next-channel: … -->` marker. A failure opens or updates an issue with
  the `ha-next` and `bug` labels. A pass adds a comment to the issue and closes it.
- **`HA dev blog watch`** (`ha-dev-blog.yml`) runs `script/ha_blog_watch.py scan`
  each week. It checks 22 days of posts to cover late or failed runs. A manual
  run accepts `days`. It reads the developer blog feed, takes inline code from
  paragraphs and list items that announce a change, searches the integration's
  code (ignoring comments and strings), and opens one `HA dev blog: <post title>`
  issue with `ha-dev-blog` and `enhancement` labels per match.

The workflow creates a label first if it does not exist. It sets `bug` or
`enhancement` when it opens an issue. A `GITHUB_TOKEN` issue does not start
`issue-labeler.yml`.

Set `HA_VERSION` to a tag, `dev`, or a 40-character Core commit. On each run,
`script/hassfest` updates its sparse Core checkout to that target. From Core
2026.11, `packages/hassfest` contains the validator. The script calls
`uv run --no-project --with-editable <core>/packages/hassfest`. Make sure `uv`
is on `PATH`. Install the `homeassistant` version that matches the validation
target.
