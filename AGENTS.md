# AI Agent Instructions — ha-unraid

> **Single source of truth** for all AI agents working on this repository.
> Agent wrappers (`CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`) point here.

Before you edit `CHANGELOG.md`, `README.md`, or files under `docs/`, read
[docs/agents/documentation.md](docs/agents/documentation.md) (ASD-STE100 Issue 9).

## Mandatory Development Workflow for AI Agents

All AI coding agents must follow these steps.

1. Find the GitHub issue before you write code or create a pull request (PR).
2. Use the official issue form. Use `01-bug-report.yml` for a bug or `02-enhancement-request.yml` for an enhancement.
3. Create a branch for the issue. Use `feat/<issue-id>-<description>` or `fix/<issue-id>-<description>`. Do not commit to `main`.
4. Record user-facing or architecture changes under `## [Unreleased]` in `CHANGELOG.md`.
5. Run all local test, lint, format, and type checks before you commit. Correct all errors and warnings.
6. Use `.github/PULL_REQUEST_TEMPLATE.md`. Complete each field. Link the issue as specified in **Issue and Pull Request Governance**. Complete the Pre-Submission Governance checklist. Paste the terminal output from the checks.
7. Open the PR as a draft (`gh pr create --draft`).
8. Wait for all CI checks on the draft PR to pass.
9. Complete the required verification. Then mark the PR as ready for review (`gh pr ready`).
10. Use only the free tier of Greptile for automated PR reviews.
    Resolve their actionable comments.
    Check that Codecov shows zero errors, zero warnings, and no decrease in coverage.

## ⚠️ Critical Rule: Never Bypass `unraid-api`

**This applies to each AI coding agent (Claude Code, Codex, Copilot, Gemini, etc.).**

All communication with the Unraid server **must** go through the
[`unraid-api`](https://github.com/tinkerologie/unraid-api) library.
The typed API client owns all server I/O. The library tests this code.

**You must not, under any circumstances:**

- Add direct GraphQL queries, REST/HTTP calls, websockets, SSH, or any other
  network I/O to the Unraid server from this repository.
- Re-implement, monkey-patch, vendor, fork, or work around `unraid-api`
  behaviour to "get a fix in faster."
- Parse raw server responses outside the library's typed models.

If a fix needs a missing field, query, mutation, or subscription, stop.
Also stop if the cause is a library bug. Do not add a workaround to this integration.

1. Explain to the user that the change belongs in the `unraid-api` library.
2. Open (or direct the user to open) an issue on the library repo:
   **https://github.com/tinkerologie/unraid-api**
3. Once the library ships the capability, consume it here through `UnraidClient`.

The only sanctioned data flow is:

`Entities → Coordinators → UnraidClient (unraid-api) → Unraid server`

## Context Pointers

Read the authoritative file for the area you touch instead of relying on memory.
Runtime versions, dependencies, and platforms live in `custom_components/unraid/manifest.json`
and `pyproject.toml`.

| When working on… | Read |
| --- | --- |
| `CHANGELOG.md`, `README.md`, or `docs/` | [docs/agents/documentation.md](docs/agents/documentation.md) (ASD-STE100 Issue 9) |
| Registries, config flows, device info, entity lifecycle hooks, units, diagnostics, frontend components, or HA deprecations | [docs/agents/ha-api-currency.md](docs/agents/ha-api-currency.md) |
| Coordinators, entities, server identity (`server_info["uuid"]`), error handling, testing patterns, releases, or quality scale | [docs/agents/architecture-and-patterns.md](docs/agents/architecture-and-patterns.md) |
| Domain terminology or architectural decisions | [GLOSSARY.md](GLOSSARY.md), [docs/adr/README.md](docs/adr/README.md), [docs/development/DECISIONS.md](docs/development/DECISIONS.md) |
| Issue operations or triage labels | [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md), [docs/agents/triage-labels.md](docs/agents/triage-labels.md) |
| File-type rules (`*.py`, entities, config flow, tests, translations, manifest, YAML, markdown) | `.github/instructions/<topic>.instructions.md` |

## Deprecation and API Currency

See [docs/agents/ha-api-currency.md](docs/agents/ha-api-currency.md) for the
deprecated Core API table, 2026.11/2026.12 follow-ups, deprecation test guards
(`#391`), and `HA Next` / `HA dev blog watch` workflows. Fix any deprecation
warning or `Detected that custom integration 'unraid'` log report before opening a PR.

## Quick Commands

```bash
./script/check         # API boundary, changelog STE check, pyright, ruff, codespell, hassfest
./script/lint          # ruff check --fix && ruff format
./script/test          # pytest with coverage
./script/type-check    # pyright (see pyrightconfig.json)
./script/spell-check   # codespell
./script/setup         # set up .local/ha-venv
./script/develop       # start dev Home Assistant
```

Scripts activate `.local/ha-venv`. CI installs with `uv pip install . ".[dev]"`
on Python 3.14.2. `uv.lock` is for local reproducibility. After a new `unraid-api`
release on PyPI, clear the cache before locking:

```bash
uv cache clean unraid-api && uv lock --upgrade-package unraid-api
```

## Boundaries

### Always Do

- Read existing code and the relevant context pointer before modifying.
- Extend `UnraidBaseEntity` / `UnraidEntity`, set `_attr_translation_key`, and update `strings.json` and `icons.json` for new entities.
- Key registries on `entry.runtime_data.server_info["uuid"]`, never on `ServerInfo.uuid` directly.
- Access runtime state through `entry.runtime_data` and pass `config_entry=entry` to coordinators.
- Mock `UnraidClient` methods in tests instead of HTTP or `aiohttp` transport internals (enforced by `script/check_api_boundary.py`).
- Run `./script/check` and `./script/test` before committing.

### Ask First

- Adding new platforms beyond the existing set in `custom_components/unraid/__init__.py`
- Changing coordinator polling intervals or config flow steps
- Adding new dependencies or updating `unraid-api` in `manifest.json` / `pyproject.toml`
- Changing entity unique ID format, server identity resolution, or `UnraidRuntimeData`

### Never Do

- **Bypass `unraid-api`** (no direct GraphQL, HTTP, WebSocket, SSH, or socket I/O). CI `check-api-boundary.yml` blocks direct server I/O automatically.
- Make polling intervals user-configurable (HA Core policy).
- Skip `from __future__ import annotations`, use bare `except:`, or commit secrets/credentials.
- Hardcode entity names, auto-update non-`en.json` translations, or import `homeassistant.core` at runtime in entity modules when `TYPE_CHECKING` suffices.
- Use `entity_id` for persistent identity, `hass.data[DOMAIN]` for runtime state, deprecated Core APIs, or blocking I/O in async functions.
- Remove existing tests without replacement.

## Commit Format

```text
type: short description

Longer explanation if needed.
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`.

## Issue and Pull Request Governance

These rules apply to each contributor, including AI coding agents. The full org-wide rules are in
[GOVERNANCE.md](https://github.com/tinkerologie/.github/blob/main/GOVERNANCE.md).

1. **Issue first.** Open an issue with the bug or enhancement template before you open a pull
   request. Use `[Bug]:` or `[Enhancement]:`, followed by a space and the title.
   The labeler adds `bug` or `enhancement` when it can identify the issue type.
   The labeler skips issues with `question`, `duplicate`, `invalid`, `wontfix`, or `no-type`.
   It does not add a type label again if a maintainer removed it.
2. **Link the issue.** In **Related Issues**, use `Closes #<number>`, `Fixes #<number>`, or
   `Resolves #<number>` if the PR completes the issue. GitHub then closes the issue when
   the PR merges. For partial work, use `Part of #<number>` or `Related to #<number>`.
   Link to an existing issue. You can link to an issue in another public repository
   with `owner/repo#123`. Only contributors with write access or higher can use
   `None` for maintenance work such as CI, documentation, or dependency updates.
3. **One change at a time.** GitHub limits contributors without write access to two open,
   non-draft pull requests. Draft pull requests do not count. Do not edit files that another
   open PR changes. Examples include `CHANGELOG.md`, translations, `README.md`, and generated
   bundles. Wait for the first PR to merge. Then rebase your branch before you continue.
4. **Act on the Tinkerologie-Bot report.** If the PR governance check fails, the bot lists
   all problems in one numbered comment. Correct each problem in the PR description
   or push the necessary change. The check runs again and the bot updates the comment.
5. **Rebase before review.** Rebase on `main` before you mark the PR ready for review.
6. **Resolve conflicts first.** If the PR has the `conflicts` label, rebase on `main`.
   Resolve the conflicts. Keep all `CHANGELOG.md` entries under `[Unreleased]`.
   Run the tests again. Force-push the branch before you do other work.
7. **Coverage.** Tests must cover at least 90% of the added or changed lines for
   `codecov/patch`. Add tests for uncovered lines in the Codecov comment.
   In the PR description, explain each line that still has no coverage.
   Do not decrease coverage targets or add coverage ignore rules to pass the check.
8. **Stale items.** The bot adds `stale` to issues and PRs after 14 days without activity.
   It closes them 30 days later if there is no new activity. The bot skips these labels.
   - Stale exemptions follow the [organisation's protected-label policy](https://github.com/tinkerologie/.github/blob/main/GOVERNANCE.md#5-stale-items), including Matt Pocock workflow states. Repository-specific exemptions are in `.github/workflows/stale.yml`.
