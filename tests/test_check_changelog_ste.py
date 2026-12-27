"""Tests for script/check_changelog_ste.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load_module() -> Any:
    script_path = (
        Path(__file__).resolve().parent.parent / "script" / "check_changelog_ste.py"
    )
    spec = importlib.util.spec_from_file_location("check_changelog_ste", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unreleased_detects_contractions_semicolons_and_raw() -> None:
    """Deterministic STE violations in [Unreleased] are reported."""
    mod = _load_module()
    changelog = (
        "# Changelog\n\n"
        "## [Unreleased]\n\n"
        "### Fixed\n\n"
        "- The integration doesn't log a raw traceback; it reconnects.\n"
        "- We'll also update docs, let's check what would've failed.\n\n"
        "## [2026.12.5] - 2026-12-19\n\n"
        "- Published entry with don't; raw is preserved as historical.\n"
    )

    violations = mod.check_unreleased(changelog)

    assert [lineno for lineno, _, _ in violations] == [7, 7, 7, 8]


def test_unreleased_allows_possessives_and_ignores_code_and_fences() -> None:
    """Possessives, code spans, link targets, and fenced blocks pass."""
    mod = _load_module()
    changelog = (
        "## [Unreleased]\n\n"
        "### Changed\n\n"
        "- Use Home Assistant's helper and Unraid's API for `raw_data; don't`.\n"
        "- Link [docs](https://example.test/raw;don't).\n\n"
        "```text\n"
        "raw; don't\n"
        "```\n"
    )

    assert mod.check_unreleased(changelog) == []


def test_fenced_heading_example_does_not_end_unreleased_scan() -> None:
    """A fenced example containing ## [x.y.z] does not stop checking later lines."""
    mod = _load_module()
    changelog = (
        "## [Unreleased]\n\n"
        "```markdown\n"
        "## [2026.12.6]\n"
        "```\n\n"
        "- We'll catch violations after the fenced example.\n\n"
        "## [2026.12.5] - 2026-12-19\n\n"
        "- Historical entry doesn't fail.\n"
    )

    violations = mod.check_unreleased(changelog)

    assert [lineno for lineno, _, _ in violations] == [7]
