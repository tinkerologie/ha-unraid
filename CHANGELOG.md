# Changelog

This file lists important changes to the project.

This file uses the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format.
This project uses [Calendar Versioning](https://calver.org/) (YYYY.MM.MICRO), the format Home Assistant uses.

## [Unreleased]

### Added

- Add native Home Assistant confirmations, **Read-only mode**, and **Protected workload** controls to the bundled dashboard cards ([#512](https://github.com/tinkerologie/ha-unraid/issues/512)):
  - Confirm disruptive actions through Home Assistant's `showConfirmationDialog` helper, with a browser confirmation fallback. This covers container stop, pause, and restart, VM shut down and reboot, and parity check cancel. Non-destructive actions stay single-tap.
  - Support `read_only: true` on the Docker, VM, Storage, and Unified Dashboard cards to hide state-changing controls while keeping `more-info` dialogs active.
  - Support `protected_containers` and `protected_vms` on the Docker, VM, and Unified Dashboard cards to hide power controls and show a lock indicator.
  - Expose `read_only`, `protected_containers`, and `protected_vms` in the visual `ha-form` card editor with dynamic multi-select pickers that accept custom names.
- Add a collapsible Health Summary banner and workload summary chips to the Server Overview card, plus a multi-server switcher to the Unified Dashboard card ([#513](https://github.com/tinkerologie/ha-unraid/issues/513)):
  - The Health Summary banner stays collapsed by default below the card header. It shows `"All systems healthy"` or a color-coded error and warning count.
  - The banner checks array state, parity validity and last-check errors, disk health, errors, and temperatures, unread notifications, and UPS status.
  - Expanding the banner shows clickable rows that open Home Assistant `more-info` dialogs. The banner omits disabled monitoring categories and flags `unavailable` health entities as warnings.
  - Docker and Virtual Machines summary chips show running workload counts when those entities exist. Inside the Unified Dashboard card, clicking a chip opens the Docker or VMs tab.
  - The Unified Dashboard card shows a server switcher in the header when two or more Unraid server devices exist. Switching servers updates the embedded panel and keeps the active tab selected. Standalone cards stay fixed to their configured server.
- Upgrade the Docker Containers card with Compact view, live search, sorting, Open WebUI links, and external icon control ([#514](https://github.com/tinkerologie/ha-unraid/issues/514)):
  - Add a `compact` view mode (`view_mode: "grid" | "list" | "compact"`) and a live toolbar switcher in the Docker card.
  - Show a labeled search input when more than four Docker containers exist. Search filters with the active status tab and announces filtered counts to screen readers.
  - Add live sorting by Default, Name A–Z, CPU usage, and RAM usage. The card hides CPU and RAM sort choices when no container reports those sensors. The standalone Docker card editor persists `default_sort`.
  - Show an Open WebUI link on running containers that report a valid `http:` or `https:` `web_ui_url`. The link opens in a new tab and stays visible in **Read-only mode** and on **Protected workloads**.
  - Add `show_icons` (default `true`) to the Docker and Unified Dashboard cards and editors. Setting `show_icons: false` omits external icon images and renders the built-in Docker icon.
- Upgrade the Virtual Machines dashboard card with Pause and Resume controls, Grid, List, and Compact views, live search, and sorting ([#515](https://github.com/tinkerologie/ha-unraid/issues/515)):
  - Discover `vm_pause` and `vm_resume` button entities across both Home Assistant generated and legacy entity IDs. Detect paused virtual machines from `virtual_machine_status` and switch state attributes.
  - Show a **Pause** button on running virtual machines with a native Home Assistant confirmation dialog. Show a single-tap **Resume** button on paused virtual machines. Hide both controls when their entities do not exist, in **Read-only mode**, or for **Protected workloads**.
  - Support `grid`, `list`, and `compact` values for `view_mode` through a live toolbar switcher and the visual `ha-form` editor.
  - Show a labeled search box when more than four virtual machines exist. Filter display names and original names together with status tabs, and announce visible counts for screen readers.
  - Support live and persistent sorting by **Default** (status, then name) and **Name (A–Z)** through `default_sort` on the standalone Virtual Machines card and its visual editor.
- Add disk role grouping and disk sorting to the Storage Array & Disks dashboard card ([#516](https://github.com/tinkerologie/ha-unraid/issues/516)):
  - The Storage card groups disks under **Parity**, **Array Disks**, **Pools / Cache**, and **Flash (Boot)** headings in fixed order. It hides sections that have zero disks.
  - Disk classification checks `attributes.type` first without case sensitivity, then uses disk name matching when `type` is absent.
  - A live sort selector switches between **Slot / Name**, **Fullest %**, and **Most data**. Sorting applies to **Array Disks** and **Pools / Cache** while **Parity** and **Flash (Boot)** keep their fixed order.
  - **Most data** compares formatted `used` byte values across binary units from `B` to `PB`. It places disks without parseable values at the bottom in slot order.
  - Expose `default_sort` (`slot`, `usage`, `used`) in the standalone Storage card configuration and visual `ha-form` editor. Omit it from the Unified Dashboard card editor.

### Fixed

- Keep `pytest-homeassistant` extras in `script/ha_next.py` so that the HA Next `pypi` workflow installs the pinned Bluetooth test dependencies ([#523](https://github.com/tinkerologie/ha-unraid/issues/523)).
- Require `unraid-api>=1.16.4` so that a closed WebSocket connection raises `UnraidConnectionError` instead of an unhandled `aiohttp.ClientConnectionResetError` traceback ([#520](https://github.com/tinkerologie/ha-unraid/issues/520), [unraid-api#203](https://github.com/tinkerologie/unraid-api/issues/203)). The WebSocket manager logs the closed connection at the debug level and reconnects.
- Derive the **System Health** detail on the Server Overview card from evaluated health checks when the unread alert notifications sensor is disabled ([#518](https://github.com/tinkerologie/ha-unraid/issues/518)). This prevents **System Health** from showing **No data** on default installations while the Health Summary banner reports server status.
- Use a 4-tier nominal power order for UPS Power and UPS Energy sensors ([#507](https://github.com/tinkerologie/ha-unraid/issues/507)). A positive **UPS nominal power (W)** option overrides the server value. A value of `0` uses Unraid **Override UPS Capacity** or the API reading automatically. This change requires `unraid-api>=1.16.3`.

### Changed

- Update the frontend build toolchain to `@playwright/test` `1.66.1`, `jsdom` `31.3.0`, `typescript` `7.1.2`, and `vite` `8.4.6`, and rebuild the bundled dashboard cards.
- Upgrade the frontend CI workflow from Node.js 22 to Node.js 26 Active LTS and require `node ^24.15.0 || >=26.0.0` in `frontend/package.json`.
- Tighten developer tooling, CI workflows, and agent documentation:
  - Move Home Assistant API currency, architecture, and testing references from `AGENTS.md` into `docs/agents/ha-api-currency.md` and `docs/agents/architecture-and-patterns.md`.
  - Remove stale version caches from `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and `.github/copilot-instructions.md`.
  - Remove `ready_for_review` from `.github/workflows/ci.yml` so that promoting a draft pull request does not run CI again on the same commit. Leave `.github/workflows/validate.yml` unchanged.
  - Extend `script/check_api_boundary.py` to enforce `UnraidClient` method mocking in `tests/`.
  - Add `script/check_changelog_ste.py` for `CHANGELOG.md` `## [Unreleased]` prose checks.
  - Add `script/pip-audit` with documented ignores for upstream-unfixed Home Assistant dependency pins.
- Isolate horizontal scrolling on overflowing `.tab-strip` headers in `UnraidDashboardCard`, `UnraidDockerCard`, and `UnraidVmCard` ([#508](https://github.com/tinkerologie/ha-unraid/issues/508)). This prevents dashboard swipe-navigation plugins from hijacking tab-strip scrolls. Each strip adds `.ha-scrollbar`, `overscroll-behavior-x: contain`, and `flex: none` on tabs, and stops bubble-phase touch propagation only while overflowing.
- Prepare the integration for Home Assistant 2027.1 and later ([#505](https://github.com/tinkerologie/ha-unraid/issues/505), [#501](https://github.com/tinkerologie/ha-unraid/issues/501)):
  - Set the minimum Home Assistant version to `2026.12.0` in `hacs.json` and `pyproject.toml`, and update the test baseline to Home Assistant `2026.12.3` with `pytest-homeassistant==2026.12.3`.
  - Remove empty `homekit`, `ssdp`, and `zeroconf` discovery keys from `manifest.json`.
  - Remove registered YAML-mode frontend extra JS URLs via `remove_extra_js_url` when the last config entry unloads, and re-register cleanly on reload.

## [2026.12.5] - 2026-12-19

### Added

- Add an **Enable network monitoring** option in the integration options flow ([#491](https://github.com/tinkerologie/ha-unraid/issues/491)). It is on by default. When it is off, the integration does not query per-interface network metrics or interface details. It does not create per-interface network sensors or link binary sensors, and it removes existing ones. Use it to lower the load on Unraid servers with many Docker network interfaces.
- Add an **Enable system temperature monitoring** option in the integration options flow ([#498](https://github.com/tinkerologie/ha-unraid/issues/498)). It is on by default. When it is off, the integration requests system metrics without board and chassis temperatures. It removes the system temperature sensors and the average temperature sensor. CPU and disk temperatures remain. On API versions earlier than 4.37.6, the option has no effect.

### Changed

- The Docker, VM and Network dashboard cards now say that a monitoring option can be off when they find no resources ([#495](https://github.com/tinkerologie/ha-unraid/issues/495)). Filtered empty lists keep their current messages.
- When **Enable virtual machine monitoring** is off, the integration no longer queries virtual machines on the Unraid server ([#497](https://github.com/tinkerologie/ha-unraid/issues/497)). Diagnostics then report 0 VMs.
- Turning off **Enable Docker container monitoring** now stops all Docker requests to the Unraid server ([#496](https://github.com/tinkerologie/ha-unraid/issues/496)):
  - The integration no longer queries containers or container update statuses, or subscribes to container statistics.
  - It also removes the **Docker total CPU**, **Docker total memory %** and **Docker total memory used** sensors, and the **Container updates available** sensor.
  - It also removes the **Check container updates** and **Update all containers** buttons. Turn the option on again to restore them.
- Turning off **Enable container update sensors** now stops the container update-status request to the Unraid server ([#499](https://github.com/tinkerologie/ha-unraid/issues/499)):
  - It removes the per-container update entities, the update-available binary sensors and the **Container updates available** sensor.
  - It also removes the **Check container updates** and **Update all containers** buttons. Turn the option on again to restore them.
  - Container switches, Docker totals and container statistics continue. With Docker monitoring off, the option has no further effect.

## [2026.12.4] - 2026-12-18

### Added

- Add `entity_picture` to `ContainerUpdateAvailableBinarySensor` for valid HTTP and HTTPS icon URLs. Update binary sensors now show Docker container icons ([#489](https://github.com/tinkerologie/ha-unraid/issues/489)).

## [2026.12.3] - 2026-12-18

### Added

- Show Docker container icons on the Docker Containers dashboard card in grid and list views ([#487](https://github.com/tinkerologie/ha-unraid/issues/487)):
  - Put the container status dot on the bottom-right corner of each icon. Reduce the opacity of stopped container icons.
  - Accept only HTTP and HTTPS icon URLs. Show a Docker icon when an icon URL is missing, not valid, or does not load.
- Add `entity_picture` to `DockerContainerSwitch` for valid HTTP and HTTPS icon URLs so Home Assistant entity views show Docker container icons ([#487](https://github.com/tinkerologie/ha-unraid/issues/487)).

### Fixed

- Separate disk health from disk temperature on the Storage & Disks dashboard card ([#485](https://github.com/tinkerologie/ha-unraid/issues/485)):
  - Use Unraid default temperature thresholds by disk type. HDDs warn above 45 °C and reach critical above 55 °C. SSDs and NVMe disks warn above 60 °C and reach critical above 70 °C.
  - Keep healthy SSDs at normal temperatures free of Warning badges and critical temperature colors.
  - Convert Fahrenheit disk temperature readings to Celsius before threshold comparison. Keep the sensor unit for display.
- Expose `rotational` and `transport` attributes on `DiskTemperatureSensor` and `DiskHealthBinarySensor` when available ([#485](https://github.com/tinkerologie/ha-unraid/issues/485)).

## [2026.12.2] - 2026-12-16

### Changed

- Require `unraid-api>=1.16.2` so array queries request `status` and I/O error counters for boot disks ([unraid-api#193](https://github.com/tinkerologie/unraid-api/issues/193)).

## [2026.12.1] - 2026-12-14

### Changed

- Align integration metadata, diagnostics, config flows, and runtime handling with Home Assistant 2026.12 and later ([#479](https://github.com/tinkerologie/ha-unraid/issues/479)):
  - Add `connectivity` (`network`), `integration_type` (`device`), and `loggers` (`unraid_api`) to `manifest.json`. Align `quality_scale.yaml` with Core 2026.12 rule tiers.
  - Define `ISSUE_KEYS_TO_REDACT` and `TO_REDACT` in `diagnostics.py` for Home Assistant 2027.1 repair-issue redaction. Use canonical `async_redact_data` and `StaticPathConfig` imports.
  - Mask API key fields with a password text selector. Strip whitespace from saved host and API key values. Reject blank API keys during reauthentication.
  - Guard entity description names against the Home Assistant `Undefined` sentinel. Validate container icon URLs to accept only `http` and `https` links.
  - Index container and VM lookups per refresh on `UnraidSystemData`. Tie WebSocket subscription tasks to the config entry. Cap the cached container statistics map.

### Fixed

- Keep share usage sensors while the array is stopped. The Unraid API returns no shares while the array is stopped. Before, the integration removed all share usage sensors after 3 refreshes. The sensors returned only after an integration reload. Now the sensors stay until the array starts ([#477](https://github.com/tinkerologie/ha-unraid/issues/477)).
- Create share usage sensors for shares that appear after setup, without an integration reload. This also applies when Home Assistant starts while the array is stopped. When a removed share returns, its sensor keeps its entity ID and long-term statistics ([#477](https://github.com/tinkerologie/ha-unraid/issues/477)).
- Count a missing disk or share only once for each storage refresh. Cleanup also runs after each system refresh, which occurs more frequently. Before, cleanup counted the same storage data again after each system refresh. As a result, a disk or share that was missing from one storage refresh was removed after approximately 1 minute. Now cleanup removes a disk or share after 3 storage refreshes without it ([#477](https://github.com/tinkerologie/ha-unraid/issues/477)).

## [2026.12.0] - 2026-12-03

### Added

- Add a read-only **Disk spin status** binary sensor for each rotational array, parity and cache disk. It is on when the disk is spinning and off when it is in standby, so spin history can be plotted on a dashboard. Sensors for disks added later appear without a reload.
- Add **Enable Docker container monitoring** and **Enable virtual machine monitoring** options in the integration options flow ([#448](https://github.com/tinkerologie/ha-unraid/issues/448)). When an option is off, the integration skips discovery and removes existing entities for that category. Server-level Docker summary entities, system, storage, and UPS entities remain.
- Add an **Enable UPS monitoring** option in the integration options flow ([#469](https://github.com/tinkerologie/ha-unraid/issues/469)). It is on by default. When it is off, the integration does not query UPS devices or subscribe to UPS updates, and it removes existing UPS entities. Use it when another integration, such as NUT, supplies the UPS data. With this setting, the Unraid API does not log UPS query errors. When no UPS is found or UPS monitoring is off, saving the options keeps the saved UPS capacity and nominal power values. Before, saving the options removed them.

### Changed

- Require `unraid-api>=1.16.1` to eliminate the blocking `import_module` warning when reading Unraid notifications ([unraid-api#178](https://github.com/tinkerologie/unraid-api/issues/178)).
- Raise `UpdateFailedUnreachable` on Home Assistant 2026.12 and later when the Unraid server cannot be reached. Home Assistant logs outages once at info level instead of error level ([#457](https://github.com/tinkerologie/ha-unraid/issues/457)).
- Reduce UPS queries to a server without a UPS daemon (for example, apcupsd is off because NUT controls the UPS). The Unraid API logs an error with a stack trace for each rejected query. After 3 consecutive rejections, the integration queries UPS devices every 15 minutes instead of every 30 seconds. Connection errors and timeouts do not count. A UPS event from the WebSocket subscription starts the UPS queries again at the next poll. If the integration found a UPS since the last start, it queries UPS devices on each poll. To add entities for a new UPS, reload the integration ([#465](https://github.com/tinkerologie/ha-unraid/issues/465)).
- Mark GitHub-only sections of `README.md` (badges, installation instructions, development, contributing, and license) with `ha-marketplace:exclude` comments so the Home Assistant Marketplace shows only user-facing integration documentation.

### Fixed

- Create entities for a dynamic resource again when the resource returns after Home Assistant removes its entities, without an integration reload ([#464](https://github.com/tinkerologie/ha-unraid/issues/464)).

## [2026.11.3] - 2026-11-17

### Added

- Show data rebuilds, parity syncs, checks, and disk clears in the array operation sensors and storage card ([#439](https://github.com/tinkerologie/ha-unraid/issues/439)).

### Fixed

- Show `unknown` when Unraid cannot determine if a Docker container update is available. Count only containers with a known available update ([#422](https://github.com/tinkerologie/ha-unraid/issues/422), [#444](https://github.com/tinkerologie/ha-unraid/issues/444)).
- Count each successful VM inventory once before entity cleanup. Restore the entities if a VM with the same name returns ([#438](https://github.com/tinkerologie/ha-unraid/issues/438)).

## [2026.11.2] - 2026-11-10

### Changed

- Apply ASD-STE100 Issue 9 to project documentation. Add a writing guide for contributors.
- Deliver notification events through a module for each server. The module uses the typed notification reader in unraid-api 1.16.0 ([#427](https://github.com/tinkerologie/ha-unraid/issues/427)).

### Removed

- Stop creating the Docker statistics repair and clear existing notices. Docker sensors continue to use the statistics stream ([#423](https://github.com/tinkerologie/ha-unraid/issues/423)).

### Fixed

- Restore both HA Next checks with the renamed Home Assistant pytest plugin. Use Home Assistant 2026.11.0 for the test baseline ([#431](https://github.com/tinkerologie/ha-unraid/issues/431), [#432](https://github.com/tinkerologie/ha-unraid/issues/432)).

- Count each successful Docker inventory observation once before entity cleanup. The integration finds the entities again if you create a container with the same name. It does this without a reload ([#426](https://github.com/tinkerologie/ha-unraid/issues/426)).

### Added

- Add a glossary and architecture decision records. The records link to the code and regression tests.


## [2026.11.1] - 2026-11-05

### Changed

- A rejected API key now raises only Home Assistant's own reauthentication repair, instead of that one plus a second "Authentication Failed" repair from the integration. Leftover "Authentication Failed" repairs from earlier releases are removed when the integration loads ([#420](https://github.com/tinkerologie/ha-unraid/issues/420)).

## [2026.11.0] - 2026-11-05

### Added

- A repair notice appears when running containers send no Docker statistics for 5 minutes, explaining that the Docker sensors are frozen or Unknown and that `unraid-api restart` usually restores them. It clears on its own ([#406](https://github.com/tinkerologie/ha-unraid/issues/406)).
- Catch Home Assistant deprecations in CI ([#391](https://github.com/tinkerologie/ha-unraid/issues/391)):
  - The test suite fails when the integration raises a deprecation warning or Home Assistant logs a deprecation report about it, including the class-definition report added in 2026.11. A fresh-interpreter import check of every module runs as part of the tests.
  - A weekly, non-blocking **HA Next** workflow tests the newest Home Assistant on PyPI (betas included) and Core `dev`, and keeps one `ha-next` issue per channel open while it fails.
  - A weekly **HA dev blog watch** opens a `ha-dev-blog` issue for each developer blog post that announces a change to code the integration uses.

### Changed

- Test tooling uses the official `pytest-home-assistant` plugin pinned to a matching Core commit. HA Next runs the full pytest suite on beta, release and dev targets. Automatic development commands refuse to downgrade a newer installed Home Assistant to the test pin. The minimum runtime Home Assistant version remains unchanged ([#413](https://github.com/tinkerologie/ha-unraid/issues/413)).
- Device metadata tests compare complete `DeviceInfo` objects, supporting the Home Assistant 2026.11 dataclass without relying on its temporary dictionary compatibility layer while retaining support for earlier Home Assistant versions ([#410](https://github.com/tinkerologie/ha-unraid/issues/410)).
- Releases ship `unraid.zip` with the integration's files at the zip root, built reproducibly from the files Git tracks and checked before publishing (manifest version, Python and frontend imports, card bundles). `hacs.json` sets `zip_release` and `filename`, so HACS and the Marketplace install this zip and show its download count. Releases published before this change don't carry the zip and can fail to download through HACS or the Marketplace ([#390](https://github.com/tinkerologie/ha-unraid/issues/390)).
- `SHA256SUMS` (in `sha256sum -c` format) replaces `SHA256SUM`, and each `unraid.zip` carries a signed build provenance attestation that `gh attestation verify` checks. Releases are published from a verified draft, so they work with release immutability ([#390](https://github.com/tinkerologie/ha-unraid/issues/390)).
- On Home Assistant 2026.11 and later, changing the entity ID of the notifications event or a UPS energy sensor updates it in place instead of removing and re-adding it. The re-add fallback goes away in Home Assistant 2027.11 ([#394](https://github.com/tinkerologie/ha-unraid/issues/394)).
- The manifest lists the `computers_network.nas_servers` category, so the Marketplace and the integrations catalog show Unraid under NAS & servers ([#394](https://github.com/tinkerologie/ha-unraid/issues/394)).
- The dashboard card editors use Home Assistant's own form: a device picker limited to Unraid servers, text field, drop-down lists and switch, with Home Assistant's theming, keyboard and screen-reader behaviour. Defaults are shown but not written to the card's YAML. A `server` given by name, or an option value the card doesn't offer, opens the code editor instead of being rewritten ([#395](https://github.com/tinkerologie/ha-unraid/issues/395)).

### Fixed

- The Docker statistics repair is suppressed and cleared when no Docker statistics sensor is enabled for that server. Re-enabling statistics starts a fresh five-minute observation period ([#411](https://github.com/tinkerologie/ha-unraid/issues/411)).
- **Parity status problem semantics and missing duration reporting** — `binary_sensor.parity_status` now reports `on` (Problem) only when a parity check fails or finds errors, not during every running check. Automations that used it to detect a running check should use `binary_sensor.parity_check_running`. It also sees errors found during a running check, as does `binary_sensor.parity_valid`. If the error count is unavailable, it uses the latest parity history entry on an idle server and stays unknown during a running check. `sensor.parity_check_elapsed` and `sensor.parity_check_estimated` now show real timings, and unknown instead of a misleading `0 s` when timing data is unavailable. Requires `unraid-api` 1.15.1 ([#403](https://github.com/tinkerologie/ha-unraid/issues/403)).
- In narrow dashboard cards, the header status badge (such as the VM card's "1 Running") stays beside the title when it fits, instead of always dropping onto its own line. A long badge still wraps ([#400](https://github.com/tinkerologie/ha-unraid/issues/400)).
- With Unraid API 4.37.8 or later, a stopped Docker or VM service (array stopped, Docker disabled, VM manager off) no longer makes every system entity unavailable, and VM switches, sensors and diagnostics show the VM UUID again. Requires `unraid-api` 1.14.1 ([#398](https://github.com/tinkerologie/ha-unraid/issues/398), [unraid-api#135](https://github.com/tinkerologie/unraid-api/issues/135)).
- `script/hassfest` works with Home Assistant Core 2026.11 and later, which moved the validator into `packages/hassfest`, and repairs existing local Core caches ([#391](https://github.com/tinkerologie/ha-unraid/issues/391)).
- With more than one Unraid server, each server now gets its own "Authentication Failed" repair issue: one server reconnecting no longer clears another server's issue, and **Fix** reauthenticates the server the issue is about. On Home Assistant 2026.11 the issue belongs to its config entry, and removing the entry removes the issue on every version ([#394](https://github.com/tinkerologie/ha-unraid/issues/394)).
- The server card's details grid lines up: static and clickable details now share one box, so the right-hand columns and the second row no longer sit lower or indented ([#395](https://github.com/tinkerologie/ha-unraid/issues/395)).

## [2026.10.5] - 2026-10-25

### Security

- Update the development lockfile to filelock 4.2.4, fixing [GHSA-v4x8-3wr5-3wq8](https://github.com/advisories/GHSA-v4x8-3wr5-3wq8), [GHSA-567q-5qvw-pf92](https://github.com/advisories/GHSA-567q-5qvw-pf92), and [GHSA-9vhv-jxww-xfm5](https://github.com/advisories/GHSA-9vhv-jxww-xfm5) in the pre-commit/virtualenv dependency chain ([#374](https://github.com/tinkerologie/ha-unraid/issues/374)).
- Audit all Python extras, including test and development dependencies, in the existing pre-commit vulnerability check.

### Added

- Show cached Docker image, installed tag, update status and available project/registry/support links in Home Assistant's release-notes panel. Avoid referring to a missing link in update summaries. Actual target versions and changelogs remain dependent on upstream metadata ([#258](https://github.com/tinkerologie/ha-unraid/issues/258), [client #132](https://github.com/tinkerologie/unraid-api/issues/132)).
- Optional Docker Pause and Unpause buttons, disabled by default, with state-aware Pause/Resume dashboard controls and a Paused filter in Docker and unified card editors ([#380](https://github.com/tinkerologie/ha-unraid/issues/380)).

- Align all eight dashboard cards and editors with Home Assistant theme and design tokens, readable light/dark/custom-theme colours, keyboard and screen-reader semantics, 40px/48px touch targets, reduced motion, and responsive RTL layouts. Keep Sections heights content-driven and show only relevant editor fields ([#370](https://github.com/tinkerologie/ha-unraid/issues/370)).

- Discover hardware temperature entities when valid readings first arrive after setup, retaining entity identities through missing and restored readings, including prolonged telemetry gaps ([#203](https://github.com/tinkerologie/ha-unraid/issues/203)).
- Docker and VM cards show actual workload names, support optional YAML label overrides, and retain full-name tooltips. VM cards now offer running/stopped filters; both card types support a persisted default filter through the visual editor ([#370](https://github.com/tinkerologie/ha-unraid/issues/370)).

### Fixed

- Show paused Docker containers separately from running and stopped containers, including counts, sorting and status labels. Refresh state when unpausing succeeds but Stop fails ([#380](https://github.com/tinkerologie/ha-unraid/issues/380)).

- Correct dashboard RAM subtitles to use native used-memory readings, populate array capacities from current attributes, and join suffixed disk metrics into one row per physical or boot device. Exclude aggregate parity rows and network interfaces owned by other integrations or servers, and respect Home Assistant traffic display units and formatting ([#378](https://github.com/tinkerologie/ha-unraid/issues/378)).

- Normalize Docker aggregate CPU and memory percentages to 0–100% of host capacity: use logical CPU threads for CPU and actual container bytes divided by host RAM for memory. Require complete readings, preserve zero, and keep entity IDs unchanged. Automations using the previous aggregate percentage scales may need threshold adjustments ([#202](https://github.com/tinkerologie/ha-unraid/issues/202)).
- Compute Docker total memory used from actual running-container byte readings instead of percentages multiplied by host RAM; exclude stopped or stale containers and retain unknown when readings are missing. Document the five existing host/Docker summary sensors. ZFS ARC metrics remain dependent on upstream API support ([#202](https://github.com/tinkerologie/ha-unraid/issues/202)).

- Restore hardware temperature metrics on Unraid API 4.37.6 and later using standby-aware collection, while keeping older or unknown API versions on polling that omits temperature queries to avoid waking disks ([#369](https://github.com/tinkerologie/ha-unraid/issues/369), [#203](https://github.com/tinkerologie/ha-unraid/issues/203), [#211](https://github.com/tinkerologie/ha-unraid/issues/211)). Polling intervals are unchanged. Reload the integration after upgrading the server API to discover temperature entities.

### Changed

- Keep Docker container switches on while paused; Stop unpauses before stopping. Disable dashboard Restart while paused ([#380](https://github.com/tinkerologie/ha-unraid/issues/380)).

- Require unraid-api 1.14.0, including native Docker restart support with an older-API fallback. Expose optional VM UUID attributes and include redacted VM UUIDs in diagnostics without changing entity identities.
- Update the development lockfile to Pillow 13.0.0 to clear the dependency audit's decoder security advisories.

### Known limitations

- ZFS ARC metrics ([#202](https://github.com/tinkerologie/ha-unraid/issues/202)), host reboot/shutdown ([#176](https://github.com/tinkerologie/ha-unraid/issues/176)), and VM hibernation ([#284](https://github.com/tinkerologie/ha-unraid/issues/284)) require additional official Unraid GraphQL API support. These issues remain open.
- Target image versions and genuine Docker release changelogs ([#258](https://github.com/tinkerologie/ha-unraid/issues/258)) also require upstream metadata. Cached image details and general project links are available in this release; the issue remains open.

## [2026.10.4] - 2026-10-18

### Fixed

- **WebSocket errors logged every few minutes on quiet servers** ([tinkerologie/unraid-api#118](https://github.com/tinkerologie/unraid-api/issues/118)): subscriptions that see no events for 5 minutes (notifications, UPS, array and container stats on an idle server) logged `Unexpected error in ... WebSocket` with a `TimeoutError` traceback each time they timed out and reconnected. unraid-api 1.13.2 raises its own `UnraidTimeoutError` for these idle timeouts, which the integration already treats as a normal reconnect, so they are now logged at debug level only. Entity data was never affected.

### Changed

- **unraid-api bumped to 1.13.2**: also closes the WebSocket when a subscription handshake fails ([tinkerologie/unraid-api#119](https://github.com/tinkerologie/unraid-api/issues/119)).

## [2026.10.3] - 2026-10-16

### Fixed

- **Duplicate entity IDs with multiple servers sharing a placeholder SMBIOS UUID** ([#351](https://github.com/tinkerologie/ha-unraid/issues/351)): Servers whose firmware reports a known placeholder UUID (for example `03000200-0400-0500-0006-000700080009` on TerraMaster and other AMI-based units) could be added twice thanks to the hostname-qualified config entry unique ID introduced in [#183](https://github.com/tinkerologie/ha-unraid/pull/183), but entities and the server device were still keyed on the raw UUID, so the second server's entities were rejected with `Platform unraid does not generate unique IDs`. The runtime server identity now follows the config entry's hostname-qualified unique ID for placeholder servers. Entities, the server device, stale-entity cleanup, device removal and diagnostics all use that one resolved identity. Servers with a real UUID, host-fallback entries and legacy entries are unchanged.
  - **Automatic migration**: on setup, entity unique IDs and the server device identifier that belong to the config entry are re-keyed from the raw placeholder prefix to the hostname-qualified prefix. Entity IDs, names, areas and other customisations are kept. The migration is idempotent and never deletes records.
  - **If you applied the workaround from the issue** (replacing `server_info["uuid"]` with `entry.unique_id` locally) and already re-added the servers, nothing changes. If stale raw-prefixed entities remain from before the workaround, setup logs a `Cannot migrate ... already uses it` warning naming both entities; remove the stale one under *Settings > Devices & services > Entities* and reload the integration.

### Changed

- **Deprecated Home Assistant patterns removed** ([#358](https://github.com/tinkerologie/ha-unraid/issues/358)): percentage sensors use `UnitOfRatio.PERCENTAGE` and storage sensors suggest `UnitOfInformation.GIBIBYTES` instead of string literals (identical values, no state or statistics change); the config and repair flows import the Probatio validation engine that Home Assistant 2026.9+ ships instead of the `voluptuous` alias; repair flow steps are typed with `RepairsFlowResult`; tooling targets Python 3.14 (ruff `py314`, CI 3.14.2), which clears the schema and flow-result pyright errors the type check previously reported.
- Minimum Home Assistant version is now 2026.9.0 (`hacs.json`, `pyproject.toml`): 2026.8 introduced the per-config-entry device registry APIs the identity migration relies on, and 2026.9 ships the Probatio validation engine the flows import.
- AI agent guidance (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.github/instructions/*.md`) refreshed for Home Assistant 2026.10 developer practice: Python 3.14, all six entity platforms, websocket manager runtime data, the server identity rule, registry-migration patterns and the deprecations that must not be reintroduced.
- Pull requests get path labels and at most one type label, `bug` or `enhancement`, from the shared tinkerologie PR labeler. Dependabot pull requests whose largest update is a patch or minor version merge automatically once the checks and commit statuses on their head commit have finished without a failure (a Codecov check that is still pending is not waited for; a Codecov failure blocks); majors, and pull requests with open review threads, stay for review.
- Release workflows hardened (least-privilege job permissions, no expressions in shell scripts, no persisted checkout credentials, no dependency caches); scheduled workflows run on Australia/Brisbane time. LICENSE now contains the complete Apache License 2.0 text.
- Tinkerologie-Bot governance report updated to v1.4.3: an older run can no longer post a stale report after a newer run passed. Workflow formatting tidied.
- Repository standardised to the tinkerologie layout (STANDARDS.md in tinkerologie/.github): workflows renamed to the standard set (CI, Validate, Release, PR Governance, ...), every action pinned to a commit SHA, shared Dependabot, `.editorconfig`, `.gitattributes` and `CODEOWNERS` files, and organization-wide labels and community files.
- Tinkerologie-Bot's comment is now a readable "Pull request checklist": each problem is a numbered heading with plain-English guidance and its items listed underneath, and report updates for a pull request are serialised so an older run can never overwrite a newer one.
- Contribution governance: issues without a `bug` or `enhancement` label are labeled automatically when their type can be determined (issues labeled `question`, `duplicate`, `invalid`, `wontfix`, or `no-type` are skipped), so CodeRabbit can plan them. Pull requests that conflict with the default branch are labeled, and their authors are notified in a comment. Stale issues and pull requests are labeled after 14 days without activity and closed 30 days later. PR governance now re-validates a human-authored, non-draft PR when a bot such as CodeRabbit edits its description, instead of skipping the check and reporting a pass, only maintainers with write access may use `None` instead of linking an issue, and a link to an issue that does not exist now fails the check. Codecov patch coverage must now reach 90%.
- Tinkerologie-Bot now posts one comment on pull requests that fail PR governance, listing every problem to fix, and updates it once they are fixed. PR governance runs from the default branch's workflow (`pull_request_target`), so a pull request cannot change its own check.
- Updated repository and documentation URLs to `tinkerologie` organization
- Configured Codecov GitHub Actions workflow for tokenless coverage uploads

## [2026.10.2] - 2026-10-08

### Fixed

- **Duplicate Entity Unique IDs Across Storage Inventories** ([#327](https://github.com/tinkerologie/ha-unraid/issues/327)): Fixed `Platform unraid does not generate unique IDs. ID ... already exists - ignoring ...` errors when a drive (such as a partitioned SSD used for both boot and pool/cache, or disks reported in multiple inventory lists) appears across `disks`, `parities`, `caches`, or `boot`. Disks are now deduplicated by ID preserving first-precedence inventory order, ensuring unique entity registration across disk usage, temperature, error count, disk health binary sensors, disk spin switches, and disk spin-down buttons.
- **Parity Status and Activity Accuracy in Storage Card** ([#328](https://github.com/tinkerologie/ha-unraid/issues/328)): Fixed inverted parity status and incorrect active check states in `unraid-storage-card`:
  - Corrected polarity evaluation for `binary_sensor.*_parity_valid` (`Problem` device class: `off` indicates valid/healthy, `on` indicates a problem/check needed).
  - Decoupled active check detection from progress percentage so finished checks at 100% no longer remain stuck as "In Progress", and checks starting at 0% correctly show "In Progress".
  - Correctly reflect running, paused, and idle states for parity checks and parity switches.
  - Guarded against missing, disabled, or unavailable `sensor.*_last_parity_check` entities to avoid displaying invalid or unparsed date strings.

## [2026.10.1] - 2026-10-02

### Added

- **Boot Device (Flash USB) Support**: Added integration entities (`DiskUsageSensor`, `DiskHealthBinarySensor`, `DiskTemperatureSensor`, `DiskErrorCountSensor`) for the Unraid USB boot disk (`data.boot`), enabling monitoring of flash drive capacity, filesystem, device path, temperature, error counts, and operational health.
- **Dedicated User Shares Card (`unraid-shares-card`)**: Created a dedicated Lovelace card displaying user shares with disk usage progress bars, used/free/total capacity, share protection states (`Protected` vs. `Unprotected`), and direct filtering.
- **Dedicated Network Interfaces Card (`unraid-network-card`)**: Created a dedicated Lovelace card visualizing physical NICs, bonds, and bridges with real-time throughput metrics (inbound/outbound rates and lifetime totals), link speed badges (e.g. 10 Gbps, 1 Gbps), active link state chips, MTU, MAC addresses, and clickable LAN/FQDN WebGUI links.
- **Unified Control Center Dashboard Enhancements (`unraid-dashboard-card`)**: Added dedicated `Shares` and `Network` tabs to `unraid-dashboard-card` with custom SVG icons, providing unified one-click navigation across Server Overview, Storage & Disks, Shares, Network, Docker, VMs, and UPS.
- **Server Card System Information Expansion (`unraid-server-card`)**: Enhanced `unraid-server-card` with:
  - **System Uptime**: Robust human-readable uptime parser supporting both ISO 8601 timestamps (`sensor.*_up_since`) and epoch seconds (`sensor.*_uptime`), formatting down to days, hours, and minutes.
  - **Primary Network**: Primary network interface name and IP address (e.g. `br0: 192.168.20.21`).
  - **Network Traffic**: Active link speed and real-time live transfer rates (`↓ rx • ↑ tx`).
  - **Boot Device**: Drive name and used/total space (e.g. `Flash (2.5 GB / 29.3 GB)`).
- **Storage Card Boot Device Display (`unraid-storage-card`)**: Added `Flash (Boot)` device at the bottom of the disk tray with dedicated USB flash drive badge, `--` temperature placeholder, `Healthy` status badge, and usage percentage bar.
- **End-to-End Playwright Browser Testing & Single-Bundle CI**: Added Playwright browser test suite (`npm run test:browser`) verifying element registration, template rendering without DOM corruption, card styling, and tab switching against a live browser fixture; added GitHub Actions workflow validating frontend build integrity and browser test suites.
- **Native Subviews & Interactive More-Info Dialogs**: Added a `navigate()` navigation helper in `BaseUnraidCard` for seamless drill-down into Home Assistant native subviews (`subview: true`); added interactive click triggers across server and UPS gauge rings and detail items to open Home Assistant's native `more-info` dialogs with full historical charts and attributes.

### Fixed

- **Obsolete Lovelace Resource Cleanup**: Automatically delete stale Lovelace module resources pointing to retired standalone card bundles during integration setup/upgrade.
- **Frontend Card Metrics & Safety**: Fixed unit conversion and zero threshold in network data rates, excluded disconnected/placeholder states (`unavailable`, `unknown`, `--`) from connected interface counts, guarded share parity protection against missing color attributes, and clamped share percentage bars to 0–100%.
- **UPS Runtime Remaining Formatting (`unraid-ups-card`)**: Fixed redundant units (e.g. `1 hour 41 minutes min`) by introducing a duration formatter that preserves already-humanized runtime strings, strips accidental duplicate suffixes, and cleanly converts raw numeric minutes/seconds into readable hours and minutes.
- **Disk Error Display in Storage Card**: Replaced plain `0 err` text with status badges reflecting healthy, warning, or error states.
- **Lit Minification and Trailing Whitespace Template Leaks**: Fixed template compilation issues in minified production bundles and updated pre-commit hooks to avoid corrupting JavaScript templates.

## [2026.10.0] - 2026-10-01

### Added

- **Custom Lovelace Dashboard Cards Suite** ([#317](https://github.com/tinkerologie/ha-unraid/pull/317)): Added an official, modular Lovelace dashboard cards suite bundled directly into the integration:
  - `unraid-server-card`: System uptime, Unraid OS version, registration badge, CPU/RAM utilization progress rings and gradient bars, motherboard/CPU temperatures, and network throughput.
  - `unraid-storage-card`: Storage matrix showing array status, parity sync status and history, capacity progress rings, and individual disk health (temperatures, spin states, and read/write I/O).
  - `unraid-docker-card`: Container manager displaying active containers, status badges, CPU/memory footprints, autostart toggles, and start/stop/restart actions, with configurable grid and list views.
  - `unraid-ups-card`: Power & UPS monitor with battery charge rings, electrical load, AC voltages, estimated runtime, and adaptive status coloring.
  - `unraid-vm-card`: Virtual machine manager with state pills, memory allocation, CPU assignments, and lifecycle controls.
  - `unraid-dashboard-card`: Unified tabbed container providing single-card access to all specialized views with borderless embedded styling.

## [2026.9.2] - 2026-09-28

### Added

- **VM Status Sensors** ([#268](https://github.com/tinkerologie/ha-unraid/issues/268)): Added dedicated sensor entities (`sensor.*_vm_status_*`) for virtual machines reporting their current state (e.g. `running`, `paused`, `shutoff`, `pmsuspended`, `crashed`, `idle`, `blocked`) along with `vm_id` and `raw_state` attributes.
- **Docker Container Memory Used and Limit Sensors** ([#283](https://github.com/tinkerologie/ha-unraid/issues/283)): Added numeric memory sensors (`sensor.*_container_*_memory_used` and `sensor.*_container_*_memory_limit`, disabled by default) for Docker containers reporting exact memory usage and limit in bytes (with suggested unit MB) parsed from container WebSocket statistics, enabling numeric threshold automations (such as restarting leaking containers).

### Fixed

- **Share Entity Cleanup on Transient API Failures**: Optional share queries now
  retain the last known-good snapshot and tell entity cleanup when the query
  failed, preventing healthy share entities from being pruned after temporary
  API errors.

## [2026.9.1] - 2026-09-04

### Added

- **Docker Container Autostart Switch**: Added a configuration switch (`switch.*_container_*_autostart`, disabled by default) for each Docker container allowing users to toggle whether a container starts automatically on Unraid array start, powered by `unraid-api` v1.13.1's `update_container_autostart` mutation.
- **Network Interface Link Binary Sensors**: Added connectivity diagnostic binary sensors (`binary_sensor.*_network_*_link`) for monitorable network interfaces (physical NICs, bonds, bridges, and VLANs) reporting operational link state (`up` / `down`) along with MAC address, IP address, duplex, MTU, speed, and interface type.
- **Network Interface Speed & IP Sensors**: Added diagnostic sensors (`sensor.*_network_*_speed` in Mbit/s and `sensor.*_network_*_ip`) reporting negotiated link speeds and network IP addressing with IPv4/IPv6 details.
- **Plugin Installation Status Binary Sensor**: Added diagnostic binary sensor (`binary_sensor.*_plugin_installation_in_progress`) reporting whether plugin installation or update operations are actively running on the Unraid server.
- **Recalculate Notifications Button**: Added diagnostic button (`button.*_recalculate_notifications`) to trigger immediate recalculation of the notification overview counts on the Unraid server.
- **Clear Disk Statistics Button**: Added per-disk button (`button.*_disk_*_clear_statistics`, disabled by default) allowing users to clear read, write, and error statistics on individual array disks directly from Home Assistant.

### Changed

- **Upgrade `unraid-api` to v1.13.1**: Upgraded dependency to `unraid-api>=1.13.1` which brings Unraid OS 7.3.x and GraphQL API 4.37.x schema compatibility, network interface queries, Docker organizer models, container autostart configuration mutations (with GraphQL input type fix), individual array disk mount/unmount and statistics reset mutations, and server identity queries.
- **Refactor Plugin Query to use Typed Client Method**: Replaced direct GraphQL query `query { installedUnraidPlugins }` in `UnraidInfraCoordinator` with the official typed `api_client.get_installed_unraid_plugins()` method provided in `unraid-api` v1.13.1, eliminating direct GraphQL usage and ensuring full adherence to the API boundary architecture.

## [2026.9.0] - 2026-09-02

### Fixed

- **Sensors Do Not Round Correctly in Templates and External Dashboards** ([#296](https://github.com/tinkerologie/ha-unraid/issues/296), [#302](https://github.com/tinkerologie/ha-unraid/pull/302)): Numeric sensor values (CPU, RAM, Swap, Temperatures, Array usage, Share usage, Docker stats, UPS metrics) are now cleanly rounded in `native_value` to match their natural resolution and `suggested_display_precision`. Templates (e.g. `{{ states('sensor.tower_cpu_usage') }}`), external dashboards (Homarr, MQTT, Node-RED, REST), and automations now receive clean, expected numerical values matching the Home Assistant frontend display without requiring manual `| round(...)` filters in YAML.
- **Dynamic Entity Pruning on Optional Query Failures** ([#297](https://github.com/tinkerologie/ha-unraid/issues/297), [#302](https://github.com/tinkerologie/ha-unraid/pull/302)): Optional queries for Docker containers, VMs, UPS devices, and network metrics now return `None` on caught network/API errors rather than an empty list, allowing `UnraidSystemCoordinator` to retain last known-good cached data and preventing entity cleanup from incorrectly pruning active entities when an optional query fails.

## [2026.8.1] - 2026-08-31

### Fixed

- **CPU usage unavailable when GraphQL returns a local URL without a host** ([#299](https://github.com/tinkerologie/ha-unraid/issues/299), [#300](https://github.com/tinkerologie/ha-unraid/pull/300)) Huge thanks to **@sephirothx** for this contribution! 🎉

## [2026.8.0] - 2026-08-29

### Fixed

- **Aggressive Dynamic Entity Purging on Transient API Gaps** ([#293](https://github.com/tinkerologie/ha-unraid/issues/293), [#294](https://github.com/tinkerologie/ha-unraid/pull/294)): Dynamic entity cleanup now requires a resource to be absent for 3 consecutive successful coordinator refreshes before removing its entities and orphaned devices. Previously, any single successful refresh where the Unraid API transiently omitted a resource (such as UPS data) would immediately purge all associated entities, breaking user dashboards and automations. The missing streak counter resets whenever a resource reappears, and stored counters are automatically cleaned up when entities are removed. Huge thanks to **@yzxcj797** for this contribution! 🎉

## [2026.6.3] - 2026-06-25

### Changed

- **Docker Container Update Entities Show Real Versions and Release Links** ([#258](https://github.com/tinkerologie/ha-unraid/issues/258)): Per-container update entities now display the actual Docker image tag as the installed version (e.g. `1.25.0` or `latest`) instead of the placeholder `installed`, and expose a `release_url` linking to the container's project, registry, or support page so the upstream changelog/release notes are one click away from the update dialog. A short release summary is shown when an update is available. The exact target version number and embedded release-notes text are not surfaced because the Unraid GraphQL API only reports a boolean `isUpdateAvailable` flag (no version or release-notes fields); when an update is pending, `latest_version` therefore shows a descriptive "Update available" marker.

### Fixed

- **Parity Check Speed Always Reading 0** ([#260](https://github.com/tinkerologie/ha-unraid/issues/260)): The `sensor.*_parity_check_speed` value was incorrectly divided by `1024 * 1024`, so it effectively always reported `0` MB/s. The Unraid API already reports parity speed directly in MB/s, so the conversion has been removed and the sensor's unit corrected from `MiB/s` to `MB/s`. The sensor now shows the real check speed.

## [2026.6.2] - 2026-06-20

### Added

- **Automatic Stale Entity Cleanup** ([#257](https://github.com/tinkerologie/ha-unraid/issues/257)): When a Docker container, VM, disk, share, UPS device, network interface, or temperature sensor is removed from the Unraid server, all its Home Assistant entities are now pruned automatically after the next coordinator refresh. Cleanup is guarded against transient API errors — entities are only removed when the coordinator update succeeds, so a momentary network outage never causes accidental entity loss. Empty devices are also removed from the device registry. `async_remove_config_entry_device` is now implemented, enabling the "Delete" button in the device UI for orphaned devices.

## [2026.6.1] - 2026-06-11

### Added

- **Network Interface Sensors**: New inbound/outbound throughput sensors for physical NICs, bonds, and user-configured bridges (`ethN`, `bondN`, `brN`, `wlanN`, including VLAN sub-interfaces like `br0.5`) from `metrics.network`, updated every 30 seconds and displayed in human-readable units (MB/s). Attributes include the interface state plus human-readable byte totals, packet counts, errors, and drops. Auto-generated plumbing — per-container `veth*`, per-VM `vnet*`/`tap*`, loopback, and Docker/libvirt-created bridges and shims (`br-<hash>`, `docker0`, `shim-br0`, `virbr0`) — gets no entities, and any previously created sensors for such interfaces are removed automatically. Requires Unraid GraphQL API 4.35.0+ — on older servers the sensors are simply not created
- **Check Container Updates Button**: New `button.*_check_container_updates` entity that forces a re-check of remote Docker image digests (the WebGUI "Check for Updates" action). Unraid caches each container's update-available state, so update entities previously only changed after Unraid's own periodic check — this button (and automations pressing it) refreshes that state on demand ([#245](https://github.com/tinkerologie/ha-unraid/issues/245)). Requires Unraid GraphQL API 4.35.0+
- **Update All Containers Button**: New `button.*_update_all_containers` entity (disabled by default) that updates every Docker container with a pending image update in one action, equivalent to the WebGUI "Update All". Requires Unraid GraphQL API 4.35.0+
- **Dynamic Entity Addition**: Containers, VMs, and network interfaces created after the integration starts now get their entities (switches, buttons, sensors, update entities) automatically on the next coordinator refresh — previously a manual integration reload was required for new resources to appear

### Changed

- **Updated unraid-api to v1.12.0**: Adds `typed_get_containers_safe()`, network metrics support, bulk container updates, and `refresh_docker_digests()` ([release notes](https://github.com/tinkerologie/unraid-api/releases/tag/v1.12.0))
- **Test Coverage and Strict Typing**: Every integration module is now at or above 95% test coverage (964 tests, 97% total), and pyright type checking reports zero errors and zero warnings — entity base classes are now generic over their coordinator type so coordinator data and action methods are precisely typed throughout

### Fixed

- **Diagnostics Download Crash**: Downloading integration diagnostics raised `AttributeError` because the coordinators did not track `last_update_success_time` — they now extend `TimestampDataUpdateCoordinator`, and diagnostics include the real last-success timestamps

- **CPU Spikes from Docker Container Polling** ([#237](https://github.com/tinkerologie/ha-unraid/issues/237)): The periodic Docker container poll now uses the lightweight `typed_get_containers_safe()` query from unraid-api v1.12.0 ([unraid-api#69](https://github.com/tinkerologie/unraid-api/issues/69)), which omits the writable-layer size computation (`sizeRootFs`/`sizeRw`/`sizeLog`, equivalent to `docker ps --size`) and heavy payload fields (`mounts`, `networkSettings`, `labels`, port/Tailscale subselections) that the integration never used. Measured against a live server with 17 containers, the poll dropped from ~3 s of server-side work to ~0.04 s — eliminating the main remaining source of the periodic CPU spikes. All entity-visible container data (state, update availability, icons, URLs) is unaffected.

- **Array State Sensor Not Updating** ([#247](https://github.com/tinkerologie/ha-unraid/issues/247)): `sensor.*_array_state` now reflects changes (started → stopped / stopped → started) within seconds instead of waiting up to 5 minutes for the next storage coordinator poll. Re-introduces the `subscribe_array_updates` WebSocket subscription that was removed in v2026.4.1 — this time with guards against the regression that caused its removal ([#211](https://github.com/tinkerologie/ha-unraid/issues/211), [#206](https://github.com/tinkerologie/ha-unraid/issues/206)): the server emits periodic heartbeat events with no state (observed every ~30 s on API v4.35), and these are now ignored entirely. A storage refresh is requested only when the reported array state actually changes, so a stable array never triggers WebSocket-driven storage polling and spun-down disks stay asleep. Because an explicit array start/stop keeps disks active, no unexpected disk wake-ups occur from this trigger.

- **Docker Container CPU / Memory Sensors Becoming Stale After Container Recreate** ([#245](https://github.com/tinkerologie/ha-unraid/issues/245)): Container CPU, memory-usage, and memory-percent sensors now resolve the current Docker container ID from coordinator data by name on every state read, instead of using the ID frozen at entity creation time. When a container is recreated its Docker ID changes; the stale ID caused the WebSocket stats lookup to return `None` indefinitely (fixed only by an integration reload). Entities now self-heal without a reload. Aggregate Docker sensors (Total CPU, Total Memory %) are also updated to exclude stats for container IDs that are no longer present in the coordinator's container list, preventing orphaned entries from inflating totals.

- **Container CPU / Memory Sensors Stuck on "Unknown"**: The container stats WebSocket subscription streams raw `docker stats` terminal output, and the first row of every sample cycle arrives with ANSI control codes (clear-screen/cursor-home) glued onto the container ID. Because the output order is stable, the same container was affected every cycle — its stats were stored under a corrupted key that never matched, leaving that container's CPU and memory sensors permanently "Unknown". The ID is now sanitized before storing stats.

- **Stopped Containers Reporting "Unknown" or Stale Stats**: Containers that are not running never appear in the `docker stats` stream, so their CPU/memory sensors showed "Unknown" (never started since HA restart) or froze on the last streamed value (stopped while HA was running). Stopped containers now report 0% CPU, 0% memory, and `0B / 0B` memory usage, and the aggregate Docker totals exclude lingering stats from stopped containers.

## [2026.6.0] - 2026-06-01

### Added

- **Option to Disable Container Update Sensors** ([#243](https://github.com/tinkerologie/ha-unraid/issues/243)): New `enable_container_updates` toggle in the integration's options (Settings → Devices & Services → Unraid → Configure), enabled by default to preserve existing behaviour. Disable it to stop creating the per-container `update` entities — useful if you manage container updates externally or don't need update notifications. Changing the option reloads the integration and adds/removes the entities automatically.

### Fixed

- **CPU Spikes Every 30 Seconds** ([#237](https://github.com/tinkerologie/ha-unraid/issues/237), [#206](https://github.com/tinkerologie/ha-unraid/issues/206)): Reduced periodic CPU load on the Unraid server caused by the 30-second system poll. Static server information (UUID, model, CPU, OS, versions) is now captured once at setup and reused instead of being re-queried every cycle, and the comparatively expensive Docker container listing (image-update checks and writable-layer size computation) is now polled at a 60-second cadence with its result reused in between. System metrics, VMs, UPS, and notifications continue to update every 30 seconds, and container control actions (start/stop/update) still refresh container state immediately.

## [2026.5.0] - 2026-05-12

### Added

- **Unraid Notification Events** ([#232](https://github.com/tinkerologie/ha-unraid/pull/232)): New Home Assistant event entity for Unraid notifications. Exposes notification details (title, subject, description, timestamp, importance, type, link, ID) as event attributes. Now you can create Home Assistant automations that trigger on Unraid notifications. Huge thanks to **@DrBlokmeister** for this contribution! 🎉

### Fixed

- **SSL/TLS Certificate Verification for Self-Signed Certificates** ([#223](https://github.com/tinkerologie/ha-unraid/pull/223)): Fixed connection issues with Unraid servers using self-signed certificates. Implemented `ignore_ssl` configuration flag to separate HTTPS transport from certificate verification, with automatic fallback when initial certificate validation fails. Maintains backward compatibility with existing configurations. Huge thanks to **@DrBlokmeister** for this contribution! 🎉
- **Plugin Sensor Count Incorrect** ([#221](https://github.com/tinkerologie/ha-unraid/issues/221)): Fixed `sensor.unraid_plugins` reporting only API module plugins (often `1`) instead of total installed Unraid plugins. The sensor now uses `installedUnraidPlugins` from GraphQL and reports the correct installed plugin count.
- **Mover Status Stale / Incorrect** ([#226](https://github.com/tinkerologie/ha-unraid/issues/226)): Fixed `binary_sensor.mover_active` showing stale "not running" state by moving mover-status polling to the 30-second system coordinator cadence (from the 15-minute infrastructure cadence), so Home Assistant status now matches Unraid more closely.

## [2026.4.1] - 2026-04-15

### Changed

- **Updated unraid-api to v1.10.0**: Includes new `get_system_metrics_safe()` method that omits temperature sensor queries to prevent waking sleeping disks ([#50](https://github.com/tinkerologie/unraid-api/issues/50))
- **Removed Unraid OS Version Requirement**: The integration now only checks the GraphQL API version (v4.31.1+), not the Unraid OS version. Users can run any Unraid OS version as long as the API is updated via the Unraid Connect plugin ([#217](https://github.com/tinkerologie/ha-unraid/issues/217))

### Fixed

- **Disks Waking from Standby Every 30 Seconds**: Fixed system coordinator polling `metrics.temperature.sensors` via `get_system_metrics()` which triggers smartctl reads and wakes sleeping/standby disks ([#211](https://github.com/tinkerologie/ha-unraid/issues/211), [#206](https://github.com/tinkerologie/ha-unraid/issues/206)) — now uses `get_system_metrics_safe()` from unraid-api v1.10.0 which omits the temperature block entirely. CPU temperature remains available via `info.cpu.packages.temp`
- **Misleading "Unsupported Version" Error Message**: Fixed config flow error message showing outdated minimum version requirements (7.2.0 / API v4.21.0) that did not match the actual library-enforced minimums (7.2.4 / API v4.31.1), causing confusion for users on Unraid 7.2.3 or earlier ([#217](https://github.com/tinkerologie/ha-unraid/issues/217))

### Removed

- **Array Updates WebSocket Subscription**: Removed `subscribe_array_updates` WebSocket subscription that triggered storage coordinator refreshes on array state changes — these refreshes could wake spun-down disks ([#211](https://github.com/tinkerologie/ha-unraid/issues/211))
- **Parity History WebSocket Subscription**: Removed `subscribe_parity_history` WebSocket subscription that triggered storage coordinator refreshes on parity status changes — parity status is still available via the 5-minute storage coordinator poll
- **System Temperature Sensors**: Hardware temperature sensors (motherboard, chipset) from `metrics.temperature.sensors` are no longer created — these required smartctl reads that wake sleeping disks. Per-disk temperatures from the storage coordinator (5-minute poll, cached data) remain available

## [2026.4.0] - 2026-04-14

### Added

- **Docker Container Update Entities**: New `update` platform with per-container update entities ([#212](https://github.com/tinkerologie/ha-unraid/issues/212)) — shows available image updates with install action to pull the latest image directly from Home Assistant
- **Network Access Sensor**: New diagnostic sensor (`sensor.{name}_network_access`) showing the primary LAN access URL with all access URLs (LAN/WAN, IPv4/IPv6) as extra attributes — powered by the new `Network` model from unraid-api v1.9.0
- **Notification WebSocket Subscription**: Real-time notification push via `subscribe_notification_added` — new notifications trigger an immediate system coordinator refresh instead of waiting for the 30-second poll cycle
- **Parity History WebSocket Subscription**: Live parity check progress updates via `subscribe_parity_history` — parity status changes trigger an immediate storage coordinator refresh instead of waiting for the 5-minute poll cycle

### Changed

- **Updated unraid-api to v1.9.1**: Includes improved temperature filtering (bogus sensor removal in the library's `TemperatureMetrics` model validator), `ParityCheck.speed` type change from `int` to `str`, new `Network`/`AccessUrl` models, new WebSocket subscriptions for notifications and parity history, capability detection for subscription gating, and `update_container()` support
- **Parity Speed Sensor Updated**: Adapted to handle `ParityCheck.speed` being a string value (changed from `int` in unraid-api v1.9.0) — the sensor now safely converts the string to float before calculating MiB/s
- **Array Update WebSocket Throttle**: Array state WebSocket events now use a dedicated 60-second minimum interval (up from the general 10-second debounce) to prevent rapid storage coordinator refreshes from waking spun-down disks ([#211](https://github.com/tinkerologie/ha-unraid/issues/211), [#206](https://github.com/tinkerologie/ha-unraid/issues/206))

### Fixed

- **Parity Speed Sensor Type Error**: Fixed `TypeError` that would occur when `ParityCheck.speed` returned as a string (breaking change in unraid-api v1.9.0) — the sensor now handles both string and `None` values gracefully
- **WebSocket Array Heartbeats Causing Unnecessary Refreshes**: Array update events with `state=None` (periodic heartbeats) are now filtered out, preventing unnecessary storage coordinator refreshes that could wake spun-down disks and cause high CPU usage ([#211](https://github.com/tinkerologie/ha-unraid/issues/211))

### Removed

- **Flash Device Usage Sensor**: Removed `FlashUsageSensor` — the Unraid GraphQL API does not expose filesystem usage data for the boot/flash device, so this sensor was permanently unavailable ([#208](https://github.com/tinkerologie/ha-unraid/issues/208))

## [2026.3.2] - 2026-03-22

### Fixed

- **Notification Buttons Not Working**: Fixed the "Archive all unread notifications" and "Delete all archived notifications" buttons not functioning due to incorrect API method calls. The buttons now correctly call `archive_notification(notification_id)` and `delete_notification(notification_id)` for each relevant notification, allowing users to manage their Unraid notifications directly from Home Assistant.
- **Storage Coordinator Fails with HTTP 400 on Unraid 7.2.4**: Fixed storage coordinator failing to fetch array/disks/shares data on Unraid 7.2.4 due to a GraphQL schema change that added new required fields. The coordinator now uses the latest `unraid-api 1.7.1` version which includes updated queries and models compatible with Unraid 7.2.4, restoring functionality for users on that Unraid version.

## [2026.3.1] - 2026-03-20

### Added

- **WebSocket Real-Time Subscriptions**: Live data streaming via GraphQL WebSocket subscriptions for container stats, array state changes, and UPS updates — replacing polling for these data sources
  - Container CPU/memory stats pushed in real-time (no 30s poll delay)
  - Array state changes (start/stop/parity) detected instantly
  - UPS status updates received immediately
  - Automatic reconnection with exponential backoff on connection loss
- **API Version Sensor**: New diagnostic sensor showing the Unraid GraphQL API version (e.g. "4.30.1") — helps users identify if they are running the latest version of the Unraid API
- **Extended Disk Attributes**: Disk usage sensors now include rotational, transport, format, read/write/error counts, color, and temperature thresholds (warning/critical) from unraid-api v1.7.0
- **Extended Share Attributes**: Share usage sensors now include cache policy, allocator, split level, floor, COW, color, and LUKS status from unraid-api v1.7.0
- **Extended Container Attributes**: Container switches now include project URL, support URL, registry URL, auto-start order, and Tailscale status from unraid-api v1.7.0
- **Container Stats Extra Attributes**: Container CPU sensor now includes block I/O and network I/O as state attributes

### Changed

- **Updated unraid-api to v1.7.0**: New API features including WebSocket subscriptions, direct UPS power readings, extended disk/share/container metadata, and boot device fallback support
- **Container Resource Sensors Reworked**: Container CPU, memory, and memory percentage sensors now powered by WebSocket real-time data instead of coordinator polling
- **Container Resource Sensors No Longer Diagnostic**: Container CPU, memory, and memory percentage sensors moved from diagnostic entity category to primary sensors
- **UPS Power Sensor Enhanced**: Now prefers direct `currentPower` value from the API (v1.7.0+), falling back to calculated value from load percentage × nominal power. The sensor is now available when the API reports power directly, even without user-configured nominal power
- **UPS Nominal Power Auto-Detection**: UPS energy sensor now automatically detects nominal power from the API (v1.7.0+) when available, removing the need to manually configure it in integration options. User-configured nominal power is still used as a fallback for older API versions
- **Boot Device Fallback**: Storage coordinator now falls back to `bootDevices[0]` when `array.boot` is `None`, improving compatibility with different Unraid configurations

### Fixed

- **Container Stats Sensor Unique IDs**: Fixed backward-compatible unique ID format for container resource sensors (`container_{name}_{metric}`) to match existing entity registry entries, preventing duplicate/orphaned entities on upgrade
- **Disk Temperature Attributes**: Temperature thresholds (warning/critical) now included when available from the API

## [2026.3.0] - 2026-03-01

### Added

- **Unraid Version Sensor**: Diagnostic sensor showing the Unraid OS version (e.g. "7.2.3") with API version and architecture in attributes (discussion #168)
- **System Health Binary Sensors**: 7 binary sensors for monitoring array and system health
  - Mover active: Indicates if the Unraid mover is currently running
  - Disks disabled: Problem sensor — ON if any disks are disabled (with count attribute)
  - Disks missing: Problem sensor — ON if any disks are missing (with count attribute)
  - Disks invalid: Problem sensor — ON if any disks are invalid (with count attribute)
  - Safe mode: Problem sensor — ON if server is in safe mode (plugins/Docker disabled)
  - Config invalid: Problem sensor — ON if array configuration is invalid
  - Filesystems unmountable: Problem sensor — ON if any filesystems cannot be mounted (with count attribute)
- **Service Binary Sensors**: Per-service binary sensor (SMB, NFS, etc.) indicating if each service is online, with version and uptime attributes (disabled by default)
- **Container Resource Sensors**: Per-container CPU, memory usage (bytes), and memory percentage sensors for detailed Docker monitoring (disabled by default)
- **Container Update Available Binary Sensor**: Per-container binary sensor indicating if a Docker image update is available, with image and state attributes
- **Parity Check Speed Sensor**: Current parity check/rebuild speed in MB/s with elapsed time, estimated time, and progress attributes (disabled by default)
- **UPS Voltage & Health Sensors**: 3 additional UPS sensors (disabled by default)
  - Input voltage (V)
  - Output voltage (V)
  - Battery health status (e.g. "Good", "Replace")
- **VM Control Buttons**: Added 5 button entities per VM for fine control
  - Force Stop: Immediately power off VM
  - Reboot: Gracefully restart VM
  - Pause: Suspend VM execution
  - Resume: Resume paused VM
  - Reset: Hard reset VM
- **Notification Management**: Added 4 sensors and 2 buttons for notification tracking and management
  - **Sensors**: Active notifications count, Unread info/warning/alert notifications, Archived notifications total
  - **Buttons**: Archive all unread notifications, Delete all archived notifications
- **Parity History Sensors**: Added 2 sensors for parity check tracking
  - Last parity check date (timestamp of most recent check)
  - Last parity check errors count (number of errors found)
- **Registration/License Sensors**: Added 2 sensors for license monitoring
  - License type (Basic, Plus, Pro, Trial) with expiration details in attributes
  - License state (valid, expired, trial, etc.)
- **Cloud/Remote Access Binary Sensors**: Added 2 binary sensors for connectivity status
  - Cloud connected: Indicates if server is connected to Unraid's Cloud service
  - Remote access: Indicates if myunraid.net remote access is active
- **Installed Plugins Sensor**: Count of installed plugins with full plugin list (name, version) in attributes

### Changed

- **Updated unraid-api to v1.6.0**: New API features including typed vars access, container resource metrics, and UPS voltage/health data
- **Infrastructure Coordinator**: Extended to fetch system variables (vars), registration, cloud, remote access, and plugins data
- **Container Switch Attributes**: Added `image_id`, `auto_start`, `web_ui_url`, and `icon_url` to Docker container switch extra state attributes
- **VM Switch Attributes**: Added `memory`, `vcpu`, `auto_start`, and `primary_gpu` to VM switch extra state attributes
- **Entity Settings**: All new entities are disabled by default with appropriate entity categories (diagnostic/config) per HA guidelines

### Fixed

- **Container Update Entities Showing UNKNOWN**: Fixed all container update available binary sensors showing "unknown" state when the API returns `None` for `isUpdateAvailable` — now correctly treated as "no update available" (off)

## [2026.2.3] - 2026-02-07

### Changed

- **Updated unraid-api to v1.5.0**: Improved SSL/TLS detection and port handling with better error messages for unreachable servers ([#159](https://github.com/tinkerologie/ha-unraid/issues/159), [#144](https://github.com/tinkerologie/ha-unraid/issues/144))
  - Fixed connection failures when using non-standard ports with HTTP-only servers
  - Simplified port configuration - now uses single port value; library handles HTTPS fallback automatically
  - Better error reporting when custom ports are unreachable (no silent fallback to port 443)
- Removed dummy port workaround from config flow and entry setup
- Simplified connection testing logic (2 attempts instead of 3: with/without SSL verify)
- Using library's `restart_container()` convenience method in Docker restart button

### Fixed

- **SSL Detection for HTTP-Only Servers**: Fixed integration unable to connect to servers with SSL/TLS mode "No" (HTTP-only) when using custom ports ([#159](https://github.com/tinkerologie/ha-unraid/issues/159))
  - Root cause: Port configuration was preventing HTTP probe, causing library to assume HTTPS on non-standard port
  - Now correctly probes HTTP on configured port and follows redirects to discover SSL/TLS mode
- **Connection Error Messages**: Improved error reporting for unreachable custom ports - now clearly indicates port unreachable instead of SSL errors

## [2026.2.2] - 2026-02-03

### Changed

- **Fixed Polling Intervals**: Polling intervals are now fixed per Home Assistant Core integration quality guidelines ([#156](https://github.com/tinkerologie/ha-unraid/issues/156))
  - System data (CPU, RAM, Docker, VMs): 30 seconds
  - Storage data (array, disks, SMART): 5 minutes
  - Users needing custom refresh rates can use `homeassistant.update_entity` service with automations
- **Removed INTEGRATION_VERSION constant**: Version is sourced from `manifest.json` (standard HA practice)

### Fixed

- **HA Core Compliance**: Integration now follows appropriate-polling guidelines for HA Core compatibility

## [2026.2.1] - 2026-02-01

### Fixed

- **Docker Container Restart Button**: Button entity to restart Docker containers directly from Home Assistant UI

## [2026.2.0] - 2026-01-29

### Added

- **RAM Used Sensor**: New sensor showing active memory consumption (memory used by running processes), matching Unraid's "System + Docker" display. Uses `total - available` calculation to exclude cached/buffered memory that can be reclaimed
- **Sensor Entity Translations**: Added proper translation keys for all sensor entities in `strings.json` and `translations/en.json`
- **Docker Container Restart Button**: New button entity to restart Docker containers directly from Home Assistant UI

### Changed

- **Uptime Sensor**: Renamed from "Uptime" to "Up since" to better describe the timestamp device class behavior. Removed diagnostic entity category to make it a regular sensor (aligns with core HA integration pattern)
- **Control Switches**: Converted button pairs to switches for better UX:
  - **Array Switch**: Toggle array on/off (replaces separate start/stop buttons)
  - **Parity Check Switch**: Toggle parity check running state (replaces separate start/stop buttons)
  - **Disk Spin Switch**: Toggle disk spin up/down state per disk (replaces separate spin up/down buttons)
- **Disk Temperature Sensors**: Now disabled by default to reduce entity clutter. Users can enable per-disk temperature monitoring as needed

### Fixed

- **RAM Used Calculation**: Fixed RAM Used sensor to show actual memory used by processes instead of raw "used" value which incorrectly included cached/buffered memory

## [2026.01.0] - 2026-01-13

### Added

- **Custom Port Configuration**: Support for custom HTTP and HTTPS ports for users with reverse proxies or non-standard Unraid configurations ([#130](https://github.com/tinkerologie/ha-unraid/issues/130), [#131](https://github.com/tinkerologie/ha-unraid/issues/131))
  - Separate HTTP Port field (default: 80) - used for initial connection and redirect discovery
  - Separate HTTPS Port field (default: 443) - used for secure connections after redirect

### Fixed

- **VM Detection**: Fixed VMs not being detected due to incorrect GraphQL field name (`domains` → `domain`)
- **Log Spam Reduction**: Changed "Some optional features unavailable" messages from INFO to DEBUG level to prevent flooding logs when UPS, VMs, or Docker are not configured
- **Entity Rename Stability**: Fixed Docker container and VM switches reverting to default names after container/VM updates ([#133](https://github.com/tinkerologie/ha-unraid/issues/133))
  - Entity `unique_id` now uses container/VM NAME instead of ID (which changes on update)
  - Renamed entities now persist correctly across container updates and integration reloads
  - **Further Log Spam Reduction**: Changed Docker/VM service not available messages from INFO to DEBUG level during setup ([#134](https://github.com/tinkerologie/ha-unraid/issues/134))
  - Users without Docker or VMs enabled no longer see these messages in normal logs
  - Messages still available at DEBUG level for troubleshooting

## [2025.12.2] - 2025-12-30

### Fixed

- **SSL/TLS Mode Detection**: Fixed connection issues when Unraid SSL/TLS setting is configured as "No" (HTTP-only) or "Yes" (self-signed certificate). Previously only "Strict" mode with myunraid.net URLs was properly detected. ([#124](https://github.com/tinkerologie/ha-unraid/issues/124))
- **HTTP-Only Mode Support**: Integration now correctly detects and uses HTTP when Unraid's SSL/TLS is set to "No", connecting directly to `http://server-ip/graphql`
- **Self-Signed Certificate Support**: When Unraid's SSL/TLS is set to "Yes", the integration now automatically retries with SSL verification disabled after detecting self-signed certificate errors
- **SSL Verification Persistence**: The `verify_ssl` setting is now properly saved to the config entry, ensuring connections work correctly after Home Assistant restarts
- **UPS Query Failure**: Fixed integration failing when no UPS is configured on the Unraid server. UPS data is now queried separately, so users without a UPS will no longer see errors. ([#126](https://github.com/tinkerologie/ha-unraid/issues/126))
- **VM Query Failure**: Fixed integration failing when VMs are not enabled on the Unraid server. VM data is now queried separately, so users without VMs enabled will no longer see errors.
- **Docker Query Failure**: Fixed integration failing when Docker is not enabled on the Unraid server. Docker data is now queried separately, so users without Docker enabled will no longer see errors.

### Changed

- Improved redirect URL discovery to handle all three Unraid SSL/TLS modes:
  - **No**: HTTP-only mode (no redirect)
  - **Yes**: HTTPS with self-signed certificate (302 redirect to HTTPS)
  - **Strict**: HTTPS via myunraid.net with Let's Encrypt certificate (302 redirect to myunraid.net)
- Refactored system coordinator to query optional services (Docker, VMs, UPS) separately for better fault tolerance

## [2025.12.1] - 2025-12-29

### Important Migration Notice

> ⚠️ **SSH to GraphQL Transition**: Release **2025.06.11** is the **last stable SSH-based** version of this integration. Starting with 2025.12.0, this integration uses Unraid's official GraphQL API exclusively. **There is no direct migration path** - you must remove the old integration and configure fresh with a new Unraid API key. Users preferring SSH can continue using [release 2025.06.11](https://github.com/tinkerologie/ha-unraid/releases/tag/v2025.06.11).

### Changed

- Updated `iot_class` to `local_polling` (communicates with local Unraid servers, not cloud)
- Added Claude Code CLI to devcontainer for development
- Improved GraphQL error logging - errors now shown at WARNING level for easier diagnostics

### Fixed

- Security: URL validation now uses proper hostname parsing instead of substring matching
- Type safety improvements in API client

## [2025.12.0] - 2025-12-27

### Added

- Initial release with GraphQL API support for Unraid 7.2.0+
- **System Monitoring**
  - CPU usage, temperature, and power sensors
  - Memory usage (bytes and percentage)
  - System uptime sensor
  - Active notifications sensor
- **Storage Management**
  - Array state and capacity sensors
  - Parity check status and progress
  - Per-disk health binary sensors
  - Per-disk usage sensors (data and cache disks)
  - Per-share usage sensors
  - Flash (boot) device usage sensor
- **Docker Container Control**
  - Switch entities for starting/stopping containers
  - Container state, image, and status attributes
  - Automatic container discovery
- **Virtual Machine Control**
  - Switch entities for starting/stopping VMs
  - VM state attributes
  - Automatic VM discovery
- **UPS Monitoring**
  - Battery charge level sensor
  - Load percentage sensor
  - Runtime estimate sensor
  - UPS connected binary sensor
- **Array Control Buttons**
  - Array start/stop buttons
  - Parity check start/stop buttons
  - Disk spin up/down buttons
- **Binary Sensors**
  - Array started status
  - Parity check running status
  - Parity valid status
  - Per-disk health status
- **Config Flow**
  - Easy setup with host and API key
  - Connection validation during setup
  - SSL verification support
- **Options Flow**
  - Configurable system polling interval (10-300 seconds)
  - Configurable storage polling interval (60-3600 seconds)
  - UPS capacity setting for power calculation
- **Dual Coordinator Pattern**
  - System coordinator for frequent updates (default 30s)
  - Storage coordinator for disk data (default 5min)
- **Diagnostics**
  - Full diagnostic data export
  - Automatic redaction of sensitive information (API keys)
- **Pydantic Data Validation**
  - Type-safe API response parsing
  - Forward compatibility with unknown fields

### Technical Details

- Requires Home Assistant 2024.12.0+
- Requires Unraid 7.2.0+ (GraphQL API v4.21.0+)
- HTTPS required for API communication
- API key authentication via `x-api-key` header

[Unreleased]: https://github.com/tinkerologie/ha-unraid/compare/v2026.10.2...HEAD
[2026.10.2]: https://github.com/tinkerologie/ha-unraid/compare/v2026.10.1...v2026.10.2
[2026.10.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.9.2...v2026.10.1
[2026.9.2]: https://github.com/tinkerologie/ha-unraid/compare/v2026.9.1...v2026.9.2
[2026.9.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.9.0...v2026.9.1
[2026.9.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.8.1...v2026.9.0
[2026.8.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.8.0...v2026.8.1
[2026.8.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.6.3...v2026.8.0
[2026.6.3]: https://github.com/tinkerologie/ha-unraid/compare/v2026.6.2...v2026.6.3
[2026.6.2]: https://github.com/tinkerologie/ha-unraid/compare/v2026.6.1...v2026.6.2
[2026.6.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.6.0...v2026.6.1
[2026.6.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.5.0...v2026.6.0
[2026.5.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.4.1...v2026.5.0
[2026.4.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.4.0...v2026.4.1
[2026.4.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.3.2...v2026.4.0
[2026.3.2]: https://github.com/tinkerologie/ha-unraid/compare/v2026.3.1...v2026.3.2
[2026.3.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.3.0...v2026.3.1
[2026.3.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.2.3...v2026.3.0
[2026.2.3]: https://github.com/tinkerologie/ha-unraid/compare/v2026.2.2...v2026.2.3
[2026.2.2]: https://github.com/tinkerologie/ha-unraid/compare/v2026.2.1...v2026.2.2
[2026.2.1]: https://github.com/tinkerologie/ha-unraid/compare/v2026.2.0...v2026.2.1
[2026.2.0]: https://github.com/tinkerologie/ha-unraid/compare/v2026.01.0...v2026.2.0
[2026.01.0]: https://github.com/tinkerologie/ha-unraid/compare/v2025.12.2...v2026.01.0
[2025.12.2]: https://github.com/tinkerologie/ha-unraid/compare/v2025.12.1...v2025.12.2
[2025.12.1]: https://github.com/tinkerologie/ha-unraid/releases/tag/v2025.12.1
[2025.12.0]: https://github.com/tinkerologie/ha-unraid/releases/tag/v2025.12.0
