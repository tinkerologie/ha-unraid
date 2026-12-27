# Claude Code Instructions — ha-unraid

> Read **[`AGENTS.md`](AGENTS.md)** first. It is the single source of truth for
> workflow, architecture pointers, commands, boundaries, and PR governance.

## Path-Specific Instructions

Consult the matching file in `.github/instructions/` when editing:

| File Pattern | Instruction File |
| --- | --- |
| `**/*.py` | [`python.instructions.md`](.github/instructions/python.instructions.md) |
| Entity platforms (`sensor.py` ... `event.py`, `update.py`, `entity.py`) | [`entities.instructions.md`](.github/instructions/entities.instructions.md) |
| `__init__.py` / `config_flow.py` / `coordinator.py` | [`api.instructions.md`](.github/instructions/api.instructions.md) |
| `coordinator.py` / `websocket.py` / `cleanup.py` | [`coordinator.instructions.md`](.github/instructions/coordinator.instructions.md) |
| `config_flow.py` | [`config_flow.instructions.md`](.github/instructions/config_flow.instructions.md) |
| `diagnostics.py` | [`diagnostics.instructions.md`](.github/instructions/diagnostics.instructions.md) |
| `tests/**/*.py` | [`tests.instructions.md`](.github/instructions/tests.instructions.md) |
| `strings.json`, `translations/` | [`translations.instructions.md`](.github/instructions/translations.instructions.md) |
| `icons.json` | [`json.instructions.md`](.github/instructions/json.instructions.md) |
| `manifest.json` | [`manifest.instructions.md`](.github/instructions/manifest.instructions.md) |
| `quality_scale.yaml` | [`yaml.instructions.md`](.github/instructions/yaml.instructions.md) |
| `**/configuration.yaml` | [`configuration_yaml.instructions.md`](.github/instructions/configuration_yaml.instructions.md) |
| `**/*.md` | [`markdown.instructions.md`](.github/instructions/markdown.instructions.md) |
| `services.yaml` / `services.py` | [`service_actions.instructions.md`](.github/instructions/service_actions.instructions.md), [`services_yaml.instructions.md`](.github/instructions/services_yaml.instructions.md) |

## Task Prompts

Reusable step-by-step prompts live in `.github/prompts/` (sensors, entity platforms,
config options, actions, coordinator debugging, plans, integration review, translations).

## Agent Skills

- **Issue tracker:** read `docs/agents/issue-tracker.md` before issue operations.
- **Triage labels:** read `docs/agents/triage-labels.md` before triage.
- **Domain docs:** read `docs/agents/domain.md` before exploring `GLOSSARY.md` or `docs/adr/`.
