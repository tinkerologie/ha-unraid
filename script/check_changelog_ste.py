#!/usr/bin/env python3
"""
Check CHANGELOG.md [Unreleased] for deterministic ASD-STE100 Issue 9 violations.

Published changelog entries are preserved as historical records. Inline code
spans and fenced code blocks are ignored so identifiers and commands pass.

Exit 0 = clean, Exit 1 = violations found.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"

_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MARKDOWN_LINK_URL_RE = re.compile(r"\]\([^)]*\)")

# Matches common English contractions while leaving possessives
# (such as "Home Assistant's" or "Unraid's") untouched.
_CONTRACTION_RE = re.compile(
    r"\b(?:"
    r"[A-Za-z]+n't|"
    r"[A-Za-z]+'(?:ll|ve|re|d|m)|"
    r"(?:it|that|there|here|what|who|where|when|how|he|she|let)'s"
    r")\b",
    re.IGNORECASE,
)

_UNAPPROVED_RAW_RE = re.compile(r"\braw\b", re.IGNORECASE)

_CHECKS: list[tuple[re.Pattern[str], str]] = [
    (_CONTRACTION_RE, "avoid contractions in ASD-STE100 prose"),
    (re.compile(r";"), "avoid semicolons in ASD-STE100 prose"),
    (
        _UNAPPROVED_RAW_RE,
        "avoid unapproved word 'raw' in ASD-STE100 prose",
    ),
]


def _strip_code_and_urls(line: str) -> str:
    """Remove inline code spans and markdown link targets before prose checks."""
    without_code = _INLINE_CODE_RE.sub("", line)
    return _MARKDOWN_LINK_URL_RE.sub("]", without_code)


def check_unreleased(text: str) -> list[tuple[int, str, str]]:
    """Return (line_number, line_text, reason) for violations in ## [Unreleased]."""
    violations: list[tuple[int, str, str]] = []
    in_unreleased = False
    in_fence = False

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not in_unreleased:
            if stripped.startswith("## [Unreleased]"):
                in_unreleased = True
            continue

        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if stripped.startswith("## ["):
            break
        if not stripped or stripped.startswith("#"):
            continue

        prose = _strip_code_and_urls(line)
        for pattern, reason in _CHECKS:
            if pattern.search(prose):
                violations.append((lineno, line.rstrip(), reason))

    return violations


def main() -> int:
    if not CHANGELOG.is_file():
        print(f"ERROR: changelog not found: {CHANGELOG}", file=sys.stderr)
        return 1

    violations = check_unreleased(CHANGELOG.read_text(encoding="utf-8"))
    if not violations:
        print("✓ CHANGELOG.md [Unreleased] passed ASD-STE100 prose checks.")
        return 0

    print(
        "✗ ASD-STE100 prose violations in CHANGELOG.md [Unreleased] "
        "(see docs/agents/documentation.md):",
        file=sys.stderr,
    )
    for lineno, line, reason in violations:
        print(f"  CHANGELOG.md:{lineno}: {reason}", file=sys.stderr)
        print(f"    {line}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
