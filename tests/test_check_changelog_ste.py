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
        "- The integration doesn't log a raw traceback; it reconnects.\n\n"
        "## [2026.12.5] - 2026-12-19\n\n"
        "- Published entry with don't; raw is preserved as historical.\n"
    )

    violations = mod.check_unreleased(changelog)

    assert len(violations) == 3
    assert all(lineno == 7 for lineno, _, _ in violations)


def test_unreleased_ignores_code_spans_links_and_fences() -> None:
    """Code spans, link targets, and fenced blocks are exempt from prose checks."""
    mod = _load_module()
    changelog = (
        "## [Unreleased]\n\n"
        "### Changed\n\n"
        "- Preserve `raw_data; don't` identifiers and "
        "[docs](https://example.test/raw;don't).\n\n"
        "```text\n"
        "raw; don't\n"
        "```\n"
    )

    assert mod.check_unreleased(changelog) == []
