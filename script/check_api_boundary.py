#!/usr/bin/env python3
"""
Enforce the unraid-api boundary across integration and test modules.

1. Scans custom_components/unraid/ for patterns that indicate direct network I/O
   to the Unraid server, bypassing the unraid-api library (UnraidClient).
2. Scans tests/ to keep tests mocking at the public UnraidClient method boundary
   rather than importing aiohttp or mutating UnraidClient private transport state
   (tests/test_config_flow.py is exempted for aiohttp exception mapping tests).

Exit 0 = clean, Exit 1 = violations found.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "custom_components" / "unraid"
TESTS_TARGET = ROOT / "tests"

# Test files that legitimately import aiohttp exception classes to verify
# config-flow SSL/HTTP error handling.
TEST_AIOHTTP_EXEMPT: frozenset[str] = frozenset({"test_config_flow.py"})

# Each entry is (regex_pattern, violation_description).
# Patterns are matched against individual source lines (stripped).
BANNED: list[tuple[str, str]] = [
    # Synchronous HTTP
    (r"\bimport requests\b", "sync HTTP via 'requests' — use UnraidClient"),
    (r"\bfrom requests\b", "sync HTTP via 'requests' — use UnraidClient"),
    # Async HTTP alternatives
    (r"\bimport httpx\b", "HTTP via 'httpx' — use UnraidClient"),
    (r"\bfrom httpx\b", "HTTP via 'httpx' — use UnraidClient"),
    # stdlib HTTP modules
    (
        r"\bimport urllib\.request\b",
        "stdlib HTTP via 'urllib.request' — use UnraidClient",
    ),
    (
        r"\bfrom urllib\.request\b",
        "stdlib HTTP via 'urllib.request' — use UnraidClient",
    ),
    (r"\bimport urllib3\b", "HTTP via 'urllib3' — use UnraidClient"),
    (r"\bfrom urllib3\b", "HTTP via 'urllib3' — use UnraidClient"),
    (r"\bimport http\.client\b", "stdlib HTTP via 'http.client' — use UnraidClient"),
    (r"\bfrom http\.client\b", "stdlib HTTP via 'http.client' — use UnraidClient"),
    # Raw WebSocket libraries
    (r"\bimport websockets\b", "raw websockets — use UnraidClient"),
    (r"\bfrom websockets\b", "raw websockets — use UnraidClient"),
    # SSH
    (r"\bimport paramiko\b", "SSH via 'paramiko' — use UnraidClient"),
    (r"\bimport asyncssh\b", "SSH via 'asyncssh' — use UnraidClient"),
    # Raw GraphQL clients (gql, python-graphql-client, etc.)
    (r"\bfrom gql\b", "raw GraphQL client 'gql' — use UnraidClient"),
    (r"\bimport gql\b", "raw GraphQL client 'gql' — use UnraidClient"),
    (r"\bfrom python_graphql_client\b", "raw GraphQL client — use UnraidClient"),
    (r"\bimport python_graphql_client\b", "raw GraphQL client — use UnraidClient"),
    # Direct aiohttp session creation — HA's async_get_clientsession() is fine
    # when its result is passed to UnraidClient, but creating a bare ClientSession
    # for direct use bypasses the library.
    (
        r"aiohttp\.ClientSession\s*\(",
        "direct aiohttp.ClientSession() — pass HA's session to UnraidClient instead",
    ),
]

TEST_AIOHTTP_BANNED: list[tuple[str, str]] = [
    (
        r"\bimport aiohttp\b",
        "test imports 'aiohttp' — mock UnraidClient methods instead",
    ),
    (
        r"\bfrom aiohttp\b",
        "test imports from 'aiohttp' — mock UnraidClient methods instead",
    ),
]

TEST_INTERNAL_BANNED: list[tuple[str, str]] = [
    (
        r"\._resolved_url\b",
        "test accesses UnraidClient._resolved_url — mock public UnraidClient methods",
    ),
    (
        r"\._capabilities\b",
        "test accesses UnraidClient._capabilities — mock public UnraidClient methods",
    ),
]

_COMPILED = [(re.compile(pat), desc) for pat, desc in BANNED]
_TEST_AIOHTTP_COMPILED = [(re.compile(pat), desc) for pat, desc in TEST_AIOHTTP_BANNED]
_TEST_INTERNAL_COMPILED = [
    (re.compile(pat), desc) for pat, desc in TEST_INTERNAL_BANNED
]


def _scan_lines(
    path: Path, rules: list[tuple[re.Pattern[str], str]]
) -> list[tuple[int, str, str]]:
    """Scan non-comment lines in path against compiled regex rules."""
    violations: list[tuple[int, str, str]] = []
    text = path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for pattern, desc in rules:
            if pattern.search(line):
                violations.append((lineno, line.rstrip(), desc))
                break  # one report per line
    return violations


def check_file(path: Path) -> list[tuple[int, str, str]]:
    """Return list of (line_no, line_text, violation_desc) for an integration file."""
    return _scan_lines(path, _COMPILED)


def check_test_file(path: Path) -> list[tuple[int, str, str]]:
    """Return list of (line_no, line_text, violation_desc) for a test file."""
    rules = list(_TEST_INTERNAL_COMPILED)
    if path.name not in TEST_AIOHTTP_EXEMPT:
        rules = list(_TEST_AIOHTTP_COMPILED) + rules
    return _scan_lines(path, rules)


def main() -> int:
    if not TARGET.is_dir():
        print(f"ERROR: target directory not found: {TARGET}", file=sys.stderr)
        return 1

    py_files = sorted(TARGET.rglob("*.py"))
    all_violations: list[tuple[Path, int, str, str]] = []

    for path in py_files:
        for lineno, line, desc in check_file(path):
            all_violations.append((path, lineno, line, desc))

    test_files: list[Path] = []
    if TESTS_TARGET.is_dir():
        test_files = sorted(
            p
            for p in TESTS_TARGET.rglob("*.py")
            if p.name != "test_check_api_boundary.py"
        )
        for path in test_files:
            for lineno, line, desc in check_test_file(path):
                all_violations.append((path, lineno, line, desc))

    if not all_violations:
        print(
            f"✓ API boundary check passed — scanned {len(py_files)} integration "
            f"file(s) and {len(test_files)} test file(s)."
        )
        return 0

    print(
        "✗ API boundary violations detected!\n"
        "  All communication with the Unraid server MUST go through UnraidClient\n"
        "  (unraid-api library), and tests MUST mock at the UnraidClient method\n"
        "  boundary. If functionality is missing from unraid-api, open an issue\n"
        "  at https://github.com/tinkerologie/unraid-api — do NOT add a\n"
        "  workaround here.\n",
        file=sys.stderr,
    )
    for path, lineno, line, desc in all_violations:
        rel = path.relative_to(ROOT)
        print(f"  {rel}:{lineno}: {desc}", file=sys.stderr)
        print(f"    {line}", file=sys.stderr)

    print(
        f"\n{len(all_violations)} violation(s) in "
        f"{len({v[0] for v in all_violations})} file(s).",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
