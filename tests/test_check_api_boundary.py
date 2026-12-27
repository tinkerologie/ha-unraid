"""Tests for script/check_api_boundary.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load_module() -> Any:
    script_path = (
        Path(__file__).resolve().parent.parent / "script" / "check_api_boundary.py"
    )
    spec = importlib.util.spec_from_file_location("check_api_boundary", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_integration_file_rejects_direct_http(tmp_path: Path) -> None:
    """Integration modules cannot import direct HTTP or raw WebSocket clients."""
    mod = _load_module()
    bad = tmp_path / "sensor.py"
    bad.write_text("import requests\nimport websockets\n", encoding="utf-8")

    violations = mod.check_file(bad)

    assert len(violations) == 2
    assert violations[0][0] == 1
    assert violations[1][0] == 2


def test_test_file_rejects_aiohttp_and_private_client_state(tmp_path: Path) -> None:
    """Tests outside test_config_flow.py cannot import aiohttp or client internals."""
    mod = _load_module()
    bad = tmp_path / "test_websocket.py"
    bad.write_text(
        "import aiohttp\n"
        "from aiohttp import ClientError\n"
        "client._resolved_url = 'https://example'\n"
        "client._capabilities = None\n",
        encoding="utf-8",
    )

    violations = mod.check_test_file(bad)

    assert [v[0] for v in violations] == [1, 2, 3, 4]


def test_config_flow_test_exempt_from_aiohttp_ban_but_not_internals(
    tmp_path: Path,
) -> None:
    """test_config_flow.py may import aiohttp errors, not UnraidClient internals."""
    mod = _load_module()
    cf = tmp_path / "test_config_flow.py"
    cf.write_text(
        "import aiohttp\n"
        "from aiohttp import ClientConnectorError\n"
        "client._resolved_url = 'https://example'\n",
        encoding="utf-8",
    )

    violations = mod.check_test_file(cf)

    assert [v[0] for v in violations] == [3]


def test_clean_test_file_passes(tmp_path: Path) -> None:
    """Tests mocking UnraidClient methods pass with zero violations."""
    mod = _load_module()
    good = tmp_path / "test_websocket.py"
    good.write_text(
        "# import aiohttp in a comment is ignored\n"
        "from unraid_api.exceptions import UnraidConnectionError\n",
        encoding="utf-8",
    )

    assert mod.check_test_file(good) == []
