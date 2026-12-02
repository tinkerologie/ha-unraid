"""Config flow tests for the Unraid integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from aiohttp import ClientConnectorError
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_HOST, CONF_PORT, CONF_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from unraid_api.exceptions import (
    UnraidAuthenticationError,
    UnraidConnectionError,
    UnraidSSLError,
    UnraidTimeoutError,
)
from unraid_api.models import ServerInfo, UPSDevice, VersionInfo

from custom_components.unraid.config_flow import (
    CannotConnectError,
    ConfigFlow,
    SSLCertificateError,
)
from custom_components.unraid.const import (
    CONF_ENABLE_CONTAINER_UPDATES,
    CONF_ENABLE_DOCKER_MONITORING,
    CONF_ENABLE_UPS_MONITORING,
    CONF_ENABLE_VM_MONITORING,
    CONF_IGNORE_SSL,
    CONF_UPS_CAPACITY_VA,
    CONF_UPS_NOMINAL_POWER,
    DEFAULT_ENABLE_DOCKER_MONITORING,
    DEFAULT_ENABLE_VM_MONITORING,
    DEFAULT_PORT,
    DEFAULT_UPS_CAPACITY_VA,
    DEFAULT_UPS_NOMINAL_POWER,
    DOMAIN,
)

# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_setup_entry():
    """Mock setup_entry to avoid actual HA component setup."""
    with patch("custom_components.unraid.async_setup_entry", return_value=True):
        yield


@pytest.fixture
def mock_api_client() -> MagicMock:
    """Create a mock API client with standard responses."""
    mock_api = MagicMock()
    mock_api.test_connection = AsyncMock(return_value=True)
    mock_api.get_version = AsyncMock(
        return_value=VersionInfo(api="4.31.1", unraid="7.2.4")
    )
    mock_api.get_server_info = AsyncMock(
        return_value=ServerInfo(
            uuid="test-server-uuid",
            hostname="tower",
            sw_version="7.2.4",
            api_version="4.31.1",
        )
    )
    mock_api.close = AsyncMock()
    return mock_api


# =============================================================================
# User Flow Tests
# =============================================================================


async def test_user_step_form_display(hass: HomeAssistant) -> None:
    """Test user step shows form with required fields."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "host" in result["data_schema"].schema
    assert "api_key" in result["data_schema"].schema


async def test_user_step_form_includes_port_field(hass: HomeAssistant) -> None:
    """Test user step shows form with Port field."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "port" in result["data_schema"].schema


async def test_successful_connection(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test successful server connection creates config entry."""
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-api-key"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "test-server-uuid"
    assert result["title"] == "tower"
    assert result["data"] == {
        "host": "unraid.local",
        "port": DEFAULT_PORT,
        "api_key": "valid-api-key",
        "ssl": True,
        "ignore_ssl": False,
    }


async def test_successful_connection_with_custom_port(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test successful connection with custom port creates config entry."""
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ) as mock_client_class:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={
                "host": "unraid.local",
                "port": 8080,
                "api_key": "valid-api-key",
            },
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "test-server-uuid"
    assert result["data"] == {
        "host": "unraid.local",
        "port": 8080,
        "api_key": "valid-api-key",
        "ssl": True,
        "ignore_ssl": False,
    }
    mock_client_class.assert_called_with(
        host="unraid.local",
        api_key="valid-api-key",
        http_port=8080,
        verify_ssl=True,
        session=mock_client_class.call_args.kwargs["session"],
    )


async def test_connection_uses_default_port_when_not_specified(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test that default port 80 is used when not specified."""
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ) as mock_client_class:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-api-key"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "test-server-uuid"
    assert result["data"]["port"] == DEFAULT_PORT
    mock_client_class.assert_called_with(
        host="unraid.local",
        api_key="valid-api-key",
        http_port=DEFAULT_PORT,
        verify_ssl=True,
        session=mock_client_class.call_args.kwargs["session"],
    )


async def test_invalid_credentials_error(hass: HomeAssistant) -> None:
    """Test invalid API key shows authentication error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidAuthenticationError("401: Unauthorized")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "invalid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_API_KEY] == "invalid_auth"


async def test_unreachable_server_error(hass: HomeAssistant) -> None:
    """Test unreachable server shows connection error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientError("Connection refused")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.invalid", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_unraid_authentication_error(hass: HomeAssistant) -> None:
    """Test UnraidAuthenticationError from library shows auth error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidAuthenticationError("Invalid API key")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "bad-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_API_KEY] == "invalid_auth"


async def test_unraid_ssl_error(hass: HomeAssistant) -> None:
    """Test UnraidSSLError from library shows connection error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidSSLError("Certificate verification failed")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_unraid_connection_error(hass: HomeAssistant) -> None:
    """Test UnraidConnectionError from library shows connection error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidConnectionError("Connection refused")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_unraid_timeout_error(hass: HomeAssistant) -> None:
    """Test UnraidTimeoutError from library shows connection error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidTimeoutError("Connection timed out")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_aiohttp_client_connector_error(hass: HomeAssistant) -> None:
    """Test aiohttp ClientConnectorError shows connection error."""
    from socket import gaierror

    from aiohttp import ClientConnectorError

    mock_api = AsyncMock()
    # ClientConnectorError requires a ConnectionKey and OSError
    mock_api.test_connection = AsyncMock(
        side_effect=ClientConnectorError(
            connection_key=MagicMock(),
            os_error=gaierror("Name resolution failed"),
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_unsupported_version_error(hass: HomeAssistant) -> None:
    """Test old API version shows version error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(return_value=True)
    mock_api.get_server_info = AsyncMock(
        return_value=ServerInfo(
            uuid="test-uuid",
            hostname="tower",
            sw_version="6.9.0",
            api_version="4.10.0",
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "unsupported_version"


async def test_duplicate_config_entry(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test duplicate server UUID is rejected."""
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid="same-server-uuid",
        hostname="tower",
        sw_version="7.2.4",
        api_version="4.31.1",
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result1 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "key1"},
        )
        assert result1["type"] is FlowResultType.CREATE_ENTRY

        result2 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.100", "api_key": "key2"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


async def test_placeholder_uuid_combines_with_hostname(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test placeholder SMBIOS UUID is combined with hostname for unique ID."""
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid="03000200-0400-0500-0006-000700080009",
        hostname="tower",
        sw_version="7.2.4",
        api_version="4.31.1",
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.2", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "03000200-0400-0500-0006-000700080009_tower"


async def test_placeholder_uuid_allows_multiple_servers(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test two servers with same placeholder UUID but different hostnames."""
    placeholder_uuid = "03000200-0400-0500-0006-000700080009"

    # First server
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid=placeholder_uuid,
        hostname="tower",
        sw_version="7.2.4",
        api_version="4.31.1",
    )
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result1 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.2", "api_key": "key1"},
        )

    assert result1["type"] is FlowResultType.CREATE_ENTRY
    assert result1["result"].unique_id == f"{placeholder_uuid}_tower"

    # Second server with same UUID but different hostname
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid=placeholder_uuid,
        hostname="beelink",
        sw_version="7.2.4",
        api_version="4.31.1",
    )
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.5", "api_key": "key2"},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["result"].unique_id == f"{placeholder_uuid}_beelink"


async def test_placeholder_uuid_same_hostname_still_rejected(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test same placeholder UUID and hostname is still rejected."""
    placeholder_uuid = "03000200-0400-0500-0006-000700080009"
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid=placeholder_uuid,
        hostname="tower",
        sw_version="7.2.4",
        api_version="4.31.1",
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result1 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.2", "api_key": "key1"},
        )
        assert result1["type"] is FlowResultType.CREATE_ENTRY

        result2 = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.5", "api_key": "key2"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


async def test_normal_uuid_not_combined_with_hostname(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test normal (non-placeholder) UUIDs are used as-is."""
    mock_api_client.get_server_info.return_value = ServerInfo(
        uuid="real-unique-uuid-1234",
        hostname="tower",
        sw_version="7.2.4",
        api_version="4.31.1",
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "192.168.1.2", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "real-unique-uuid-1234"


async def test_hostname_validation(hass: HomeAssistant) -> None:
    """Test hostname/IP validation - empty hostname rejected."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"host": "", "api_key": "valid-key"},
    )

    assert result["type"] is FlowResultType.FORM
    assert "host" in result["errors"]


async def test_api_key_validation(hass: HomeAssistant) -> None:
    """Test API key validation - empty key rejected."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"host": "unraid.local", "api_key": ""},
    )

    assert result["type"] is FlowResultType.FORM
    assert "api_key" in result["errors"]


async def test_hostname_max_length_validation(hass: HomeAssistant) -> None:
    """Test hostname exceeding max length shows error."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    long_hostname = "a" * 255
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: long_hostname, CONF_API_KEY: "valid-api-key"},
    )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "invalid_hostname"


async def test_user_step_unknown_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test unexpected error during user step gets wrapped as cannot_connect."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=RuntimeError("Unexpected"))
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


async def test_http_error_403_shows_invalid_auth(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test HTTP 403 error is handled as invalid auth."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientResponseError(
            request_info=None, history=(), status=403, message="Forbidden"
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "bad-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_API_KEY] == "invalid_auth"


async def test_client_connector_error_shows_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test ClientConnectorError is handled as cannot connect."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    conn_key = MagicMock()
    mock_api.test_connection = AsyncMock(
        side_effect=ClientConnectorError(conn_key, OSError("Connection refused"))
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


async def test_ssl_error_retries_with_verify_disabled(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test connection errors retry with verify_ssl=False (self-signed certs)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    call_count = 0
    created_clients: list[MagicMock] = []

    def create_client(**kwargs: object) -> MagicMock:
        nonlocal call_count
        call_count += 1
        mock_api = MagicMock()
        mock_api.close = AsyncMock()
        created_clients.append(mock_api)

        if kwargs.get("verify_ssl", True) is True:
            mock_api.test_connection = AsyncMock(
                side_effect=SSLCertificateError("SSL certificate verify failed")
            )
        else:
            mock_api.test_connection = AsyncMock(return_value=True)
            mock_api.get_version = AsyncMock(
                return_value=VersionInfo(api="4.31.1", unraid="7.2.4")
            )
            mock_api.get_server_info = AsyncMock(
                return_value=ServerInfo(
                    uuid="test-uuid",
                    hostname="tower",
                    sw_version="7.2.4",
                    api_version="4.31.1",
                )
            )
        return mock_api

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", side_effect=create_client
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert call_count == 2
    assert len(created_clients) == 2
    created_clients[0].close.assert_awaited_once()
    created_clients[1].close.assert_awaited_once()
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["result"].unique_id == "test-uuid"
    assert result2["data"]["ssl"] is True
    assert result2["data"]["ignore_ssl"] is True


async def test_non_ssl_connection_error_does_not_retry_with_verify_disabled(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test non-SSL connection errors do not trigger SSL verification fallback."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    call_count = 0

    def create_client(**kwargs: object) -> MagicMock:
        nonlocal call_count
        call_count += 1
        mock_api = MagicMock()
        mock_api.close = AsyncMock()
        mock_api.test_connection = AsyncMock(
            side_effect=CannotConnectError("Cannot connect to host")
        )
        return mock_api

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", side_effect=create_client
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert call_count == 1
    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


async def test_ssl_error_on_both_attempts_returns_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test repeated SSL verification failures return cannot_connect (not unknown)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    call_count = 0

    def create_client(**kwargs: object) -> MagicMock:
        nonlocal call_count
        call_count += 1
        mock_api = MagicMock()
        mock_api.close = AsyncMock()
        mock_api.test_connection = AsyncMock(
            side_effect=SSLCertificateError("SSL certificate verify failed")
        )
        return mock_api

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", side_effect=create_client
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert call_count == 2
    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


async def test_ssl_error_shows_cannot_connect_with_hint(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test SSL errors are handled with helpful message."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=Exception("SSL certificate verify failed")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


async def test_unauthorized_in_error_message_shows_invalid_auth(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test 'unauthorized' in error message is detected as auth error."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidAuthenticationError("Request unauthorized")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "bad-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_API_KEY] == "invalid_auth"


async def test_http_500_error_shows_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test HTTP 500 error shows cannot connect."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientResponseError(
            request_info=None, history=(), status=500, message="Internal Server Error"
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "cannot_connect"


# =============================================================================
# Reauth Flow Tests
# =============================================================================


async def test_reauth_flow_shows_form(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow shows form for new API key."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"


async def test_reauth_flow_success(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test successful reauth updates the config entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new-api-key"


async def test_reauth_flow_adds_ssl_flag_for_legacy_entries(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test reauth sets CONF_SSL when legacy entries do not include it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reauth_successful"
    assert entry.data[CONF_SSL] is True
    assert entry.data[CONF_IGNORE_SSL] is False


async def test_reauth_flow_updates_ssl_flag_when_cert_changes(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth updates CONF_SSL when SSL requirements change."""
    # Entry created with SSL verification enabled
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key", CONF_SSL: True},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )

    # Mock SSL failure on first try, success with verify_ssl=False
    def create_client(**kwargs: Any) -> MagicMock:
        mock_api = MagicMock()
        mock_api.close = AsyncMock()
        if kwargs.get("verify_ssl", True):
            mock_api.test_connection = AsyncMock(
                side_effect=SSLCertificateError("SSL verify failed")
            )
        else:
            mock_api.test_connection = AsyncMock(return_value=True)
            mock_api.get_version = AsyncMock(
                return_value={"unraid": "7.2.4", "api": "4.31.1"}
            )
            mock_api.get_server_info = AsyncMock(
                return_value=ServerInfo(
                    uuid="test-uuid",
                    hostname="tower",
                    sw_version="7.2.4",
                    api_version="4.31.1",
                )
            )
        return mock_api

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", side_effect=create_client
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reauth_successful"
    assert entry.data[CONF_SSL] is True
    assert entry.data[CONF_IGNORE_SSL] is True


async def test_reauth_flow_invalid_key(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth with invalid API key shows error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=UnraidAuthenticationError("401: Unauthorized")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "invalid-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "invalid_auth"


async def test_reauth_flow_missing_entry(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow raises UnknownEntry when entry doesn't exist."""
    from homeassistant.config_entries import UnknownEntry

    with pytest.raises(UnknownEntry):
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": "nonexistent-entry-id",
            },
            data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        )


async def test_reauth_flow_cannot_connect_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow shows connection error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientError("Connection refused")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "cannot_connect"


async def test_reauth_flow_unsupported_version_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow shows unsupported version error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock()
    mock_api.get_server_info = AsyncMock(
        return_value=ServerInfo(
            uuid="test-uuid",
            hostname="tower",
            sw_version="6.0.0",
            api_version="0.0.1",
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "unsupported_version"


async def test_reauth_flow_unknown_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow wraps unexpected exceptions as cannot_connect."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=RuntimeError("Unexpected"))
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "cannot_connect"


# =============================================================================
# Options Flow Tests
# =============================================================================


async def test_options_flow_shows_general_options_without_ups(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test options flow shows general options (toggle) even without a UPS."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    # The container-updates toggle is always shown, so the form no longer aborts
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    schema_key_names = [str(k) for k in result["data_schema"].schema]
    assert CONF_ENABLE_CONTAINER_UPDATES in schema_key_names
    assert CONF_UPS_CAPACITY_VA not in schema_key_names
    assert CONF_UPS_NOMINAL_POWER not in schema_key_names


async def test_options_flow_shows_ups_options_when_ups_detected(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test options flow shows UPS options when UPS is detected."""

    @dataclass
    class MockSystemData:
        ups_devices: list

    @dataclass
    class MockRuntimeData:
        system_coordinator: MagicMock

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={CONF_UPS_CAPACITY_VA: 1000, CONF_UPS_NOMINAL_POWER: 800},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    mock_coordinator = MagicMock()
    mock_coordinator.data = MockSystemData(
        ups_devices=[UPSDevice(id="ups:1", name="APC")]
    )
    entry.runtime_data = MockRuntimeData(system_coordinator=mock_coordinator)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    schema_keys = list(result["data_schema"].schema.keys())
    schema_key_names = [str(k) for k in schema_keys]
    assert CONF_UPS_CAPACITY_VA in schema_key_names
    assert CONF_UPS_NOMINAL_POWER in schema_key_names


async def test_options_flow_toggle_default_without_ups(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test the container-updates toggle defaults to enabled when no UPS is present."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    # Form is shown (toggle is always available); toggle defaults to enabled
    assert result["type"] is FlowResultType.FORM
    toggle_marker = next(
        k
        for k in result["data_schema"].schema
        if str(k) == CONF_ENABLE_CONTAINER_UPDATES
    )
    assert toggle_marker.default() is True


async def test_options_flow_saves_ups_values(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test options flow saves UPS values when UPS is present."""

    @dataclass
    class MockSystemData:
        ups_devices: list

    @dataclass
    class MockRuntimeData:
        system_coordinator: MagicMock

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={
            CONF_UPS_CAPACITY_VA: DEFAULT_UPS_CAPACITY_VA,
            CONF_UPS_NOMINAL_POWER: DEFAULT_UPS_NOMINAL_POWER,
        },
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    mock_coordinator = MagicMock()
    mock_coordinator.data = MockSystemData(
        ups_devices=[UPSDevice(id="ups:1", name="APC")]
    )
    entry.runtime_data = MockRuntimeData(system_coordinator=mock_coordinator)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_UPS_CAPACITY_VA: 1500, CONF_UPS_NOMINAL_POWER: 1200},
    )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_UPS_CAPACITY_VA] == 1500
    assert entry.options[CONF_UPS_NOMINAL_POWER] == 1200


async def test_options_flow_fixed_polling_intervals_not_configurable(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """
    Test that polling intervals are not configurable per HA Core guidelines.

    Polling intervals should be fixed per Home Assistant Core integration quality scale.
    Users can use homeassistant.update_entity service for custom refresh rates.
    """

    @dataclass
    class MockSystemData:
        ups_devices: list

    @dataclass
    class MockRuntimeData:
        system_coordinator: MagicMock

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={CONF_UPS_CAPACITY_VA: 1000, CONF_UPS_NOMINAL_POWER: 800},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    mock_coordinator = MagicMock()
    mock_coordinator.data = MockSystemData(
        ups_devices=[UPSDevice(id="ups:1", name="APC")]
    )
    entry.runtime_data = MockRuntimeData(system_coordinator=mock_coordinator)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    schema_keys = list(result["data_schema"].schema.keys())
    schema_key_names = [str(k) for k in schema_keys]

    # Polling intervals should NOT be configurable
    assert "system_interval" not in schema_key_names
    assert "storage_interval" not in schema_key_names

    # Only UPS options should be present
    assert CONF_UPS_CAPACITY_VA in schema_key_names
    assert CONF_UPS_NOMINAL_POWER in schema_key_names


# =============================================================================
# Reconfigure Flow Tests
# =============================================================================


async def test_reconfigure_flow_shows_form(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow shows form with current values."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"


async def test_reconfigure_flow_success(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test successful reconfigure updates the config entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == "192.168.1.100"
    assert entry.data[CONF_API_KEY] == "new-key"
    assert entry.data[CONF_SSL] is True
    assert entry.data[CONF_IGNORE_SSL] is False


async def test_reconfigure_flow_updates_ssl_flag_when_cert_changes(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test reconfigure flow sets ignore_ssl when SSL fallback succeeds."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={
            CONF_HOST: "unraid.local",
            CONF_API_KEY: "old-key",
            CONF_SSL: True,
        },
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    # Simulate SSL error on first attempt and success with verify_ssl=False.
    mock_api_client.test_connection = AsyncMock(
        side_effect=[UnraidSSLError("SSL error"), True]
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == "192.168.1.100"
    assert entry.data[CONF_API_KEY] == "new-key"
    assert entry.data[CONF_SSL] is True
    assert entry.data[CONF_IGNORE_SSL] is True


async def test_reconfigure_flow_connection_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure with connection error shows error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientError("Connection refused")
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "cannot_connect"


async def test_reconfigure_flow_missing_entry(hass: HomeAssistant) -> None:
    """Test reconfigure flow raises UnknownEntry when entry is missing."""
    from homeassistant.config_entries import UnknownEntry

    with pytest.raises(UnknownEntry):
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": "nonexistent-entry",
            },
        )


async def test_reconfigure_flow_validation_errors(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow shows validation errors."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "", CONF_API_KEY: "new-key"},
    )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"][CONF_HOST] == "required"


async def test_reconfigure_flow_invalid_auth_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow shows invalid auth error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(
        side_effect=aiohttp.ClientResponseError(
            request_info=None, history=(), status=401, message="Unauthorized"
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "bad-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "invalid_auth"


async def test_reconfigure_flow_unsupported_version_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow shows unsupported version error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock()
    mock_api.get_server_info = AsyncMock(
        return_value=ServerInfo(
            uuid="test-uuid",
            hostname="tower",
            sw_version="6.0.0",
            api_version="0.0.1",
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "unsupported_version"


async def test_reconfigure_flow_unknown_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow wraps unexpected exceptions as cannot_connect."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=RuntimeError("Unexpected"))
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "cannot_connect"


async def test_reconfigure_flow_shows_port_field(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow shows form with Port field."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={
            CONF_HOST: "unraid.local",
            CONF_PORT: 8080,
            CONF_API_KEY: "old-key",
        },
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert "port" in result["data_schema"].schema


async def test_reconfigure_flow_updates_port(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test reconfigure flow can update the port."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={
            CONF_HOST: "unraid.local",
            CONF_PORT: 80,
            CONF_API_KEY: "old-key",
        },
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "unraid.local",
                CONF_PORT: 8080,
                CONF_API_KEY: "new-key",
            },
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reconfigure_successful"
    assert entry.data[CONF_PORT] == 8080


# =============================================================================
# Parametrized Error Tests
# =============================================================================


@dataclass
class ErrorTestCase:
    """Test case for parametrized error tests."""

    name: str
    exception: Exception
    expected_error_field: str
    expected_error_value: str


USER_STEP_ERROR_CASES = [
    ErrorTestCase(
        name="auth_401_error",
        exception=aiohttp.ClientResponseError(
            request_info=None, history=(), status=401, message="Unauthorized"
        ),
        expected_error_field=CONF_API_KEY,
        expected_error_value="invalid_auth",
    ),
    ErrorTestCase(
        name="auth_403_error",
        exception=aiohttp.ClientResponseError(
            request_info=None, history=(), status=403, message="Forbidden"
        ),
        expected_error_field=CONF_API_KEY,
        expected_error_value="invalid_auth",
    ),
    ErrorTestCase(
        name="server_error_500",
        exception=aiohttp.ClientResponseError(
            request_info=None, history=(), status=500, message="Internal Server Error"
        ),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="server_error_502",
        exception=aiohttp.ClientResponseError(
            request_info=None, history=(), status=502, message="Bad Gateway"
        ),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="server_error_503",
        exception=aiohttp.ClientResponseError(
            request_info=None, history=(), status=503, message="Service Unavailable"
        ),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="connection_refused",
        exception=aiohttp.ClientError("Connection refused"),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="dns_resolution_failed",
        exception=aiohttp.ClientError("DNS resolution failed"),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="unauthorized_in_message",
        exception=UnraidAuthenticationError("401: Unauthorized"),
        expected_error_field=CONF_API_KEY,
        expected_error_value="invalid_auth",
    ),
    ErrorTestCase(
        name="timeout_error",
        exception=aiohttp.ClientError("Connection timeout"),
        expected_error_field=CONF_HOST,
        expected_error_value="cannot_connect",
    ),
]


@pytest.mark.parametrize(
    "test_case",
    USER_STEP_ERROR_CASES,
    ids=[tc.name for tc in USER_STEP_ERROR_CASES],
)
async def test_user_step_parametrized_errors(
    hass: HomeAssistant, mock_setup_entry: None, test_case: ErrorTestCase
) -> None:
    """Test various error conditions during user step (parametrized)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=test_case.exception)
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "test-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert (
        result2["errors"][test_case.expected_error_field]
        == test_case.expected_error_value
    )


REAUTH_ERROR_CASES = [
    ErrorTestCase(
        name="reauth_invalid_auth",
        exception=UnraidAuthenticationError("401: Unauthorized"),
        expected_error_field="base",
        expected_error_value="invalid_auth",
    ),
    ErrorTestCase(
        name="reauth_connection_error",
        exception=aiohttp.ClientError("Connection refused"),
        expected_error_field="base",
        expected_error_value="cannot_connect",
    ),
    ErrorTestCase(
        name="reauth_unexpected_error",
        exception=RuntimeError("Unexpected failure"),
        expected_error_field="base",
        expected_error_value="cannot_connect",
    ),
]


@pytest.mark.parametrize(
    "test_case",
    REAUTH_ERROR_CASES,
    ids=[tc.name for tc in REAUTH_ERROR_CASES],
)
async def test_reauth_parametrized_errors(
    hass: HomeAssistant, mock_setup_entry: None, test_case: ErrorTestCase
) -> None:
    """Test various error conditions during reauth step (parametrized)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_REAUTH,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=test_case.exception)
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert (
        result2["errors"][test_case.expected_error_field]
        == test_case.expected_error_value
    )


RECONFIGURE_ERROR_CASES = [
    ErrorTestCase(
        name="reconfigure_invalid_auth",
        exception=UnraidAuthenticationError("401: Unauthorized"),
        expected_error_field="base",
        expected_error_value="invalid_auth",
    ),
    ErrorTestCase(
        name="reconfigure_connection_error",
        exception=aiohttp.ClientError("Connection refused"),
        expected_error_field="base",
        expected_error_value="cannot_connect",
    ),
]


@pytest.mark.parametrize(
    "test_case",
    RECONFIGURE_ERROR_CASES,
    ids=[tc.name for tc in RECONFIGURE_ERROR_CASES],
)
async def test_reconfigure_parametrized_errors(
    hass: HomeAssistant, mock_setup_entry: None, test_case: ErrorTestCase
) -> None:
    """Test various error conditions during reconfigure step (parametrized)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=test_case.exception)
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert (
        result2["errors"][test_case.expected_error_field]
        == test_case.expected_error_value
    )


# =============================================================================
# Edge Case Tests
# =============================================================================


async def test_options_flow_shows_general_options_from_user_flow(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Test options flow shows general options without UPS after initial setup."""
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-api-key"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]

    # Options flow shows the container-updates toggle even without a UPS
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    schema_key_names = [str(k) for k in result["data_schema"].schema]
    assert CONF_ENABLE_CONTAINER_UPDATES in schema_key_names


async def test_version_parsing_failure_rejected(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test that missing API version string results in connection rejection."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(return_value=True)
    mock_api.get_server_info = AsyncMock(
        return_value=ServerInfo(
            uuid="test-uuid",
            hostname="tower",
            sw_version="7.2.4",
            api_version=None,
        )
    )
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "unsupported_version"


async def test_user_flow_generic_exception_converted_to_cannot_connect(
    hass: HomeAssistant,
) -> None:
    """Test user flow converts generic exceptions to cannot_connect error."""
    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=RuntimeError("Unexpected error"))
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"host": "unraid.local", "api_key": "valid-key"},
        )

    # Generic exceptions are converted to cannot_connect via _handle_generic_error
    assert result["type"] is FlowResultType.FORM
    assert result["errors"][CONF_HOST] == "cannot_connect"


async def test_reauth_flow_missing_entry_aborts(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth flow is cleaned up when entry is removed during flow."""
    from homeassistant.data_entry_flow import UnknownFlow

    # Create a valid entry first
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    # Start the reauth flow
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["step_id"] == "reauth_confirm"

    # Remove the entry - HA Core cleans up associated flows
    await hass.config_entries.async_remove(entry.entry_id)

    # Flow is cleaned up when entry is removed, so configuring it raises UnknownFlow
    with pytest.raises(UnknownFlow):
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-key"},
        )


async def test_reconfigure_flow_generic_exception_converted_to_cannot_connect(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure flow converts generic exceptions to cannot_connect error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_PORT: 80, CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    mock_api = AsyncMock()
    mock_api.test_connection = AsyncMock(side_effect=RuntimeError("Unexpected error"))
    mock_api.close = AsyncMock()

    with patch(
        "custom_components.unraid.config_flow.UnraidClient", return_value=mock_api
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "new-host.local", CONF_PORT: 80, CONF_API_KEY: "new-key"},
        )

    # Generic exceptions are converted to cannot_connect via _handle_generic_error
    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "cannot_connect"


async def test_user_step_truly_unexpected_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test an exception escaping _test_connection maps to the unknown error."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch.object(ConfigFlow, "_test_connection", side_effect=RuntimeError("boom")):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "unknown"


async def test_reauth_flow_truly_unexpected_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reauth maps exceptions escaping _test_connection to unknown."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    with patch.object(ConfigFlow, "_test_connection", side_effect=RuntimeError("boom")):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "unknown"


async def test_reconfigure_flow_truly_unexpected_error(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test reconfigure maps exceptions escaping _test_connection to unknown."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )

    with patch.object(ConfigFlow, "_test_connection", side_effect=RuntimeError("boom")):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "new-key"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"]["base"] == "unknown"


async def test_ssl_fallback_failing_with_auth_error_is_reraised(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Test the verify_ssl=False fallback re-raises auth errors."""
    from custom_components.unraid.config_flow import (
        InvalidAuthError,
        SSLCertificateError,
    )

    flow = ConfigFlow()
    flow.hass = hass

    attempts = []

    async def fake_validate(client, host) -> None:
        attempts.append(client)
        if len(attempts) == 1:
            msg = "self-signed"
            raise SSLCertificateError(msg)
        msg = "bad key"
        raise InvalidAuthError(msg)

    with (
        patch.object(ConfigFlow, "_validate_connection", side_effect=fake_validate),
        patch(
            "custom_components.unraid.config_flow.UnraidClient",
            return_value=AsyncMock(),
        ),
        pytest.raises(InvalidAuthError),
    ):
        await flow._test_connection(
            {CONF_HOST: "unraid.local", CONF_API_KEY: "key", CONF_PORT: 80}
        )

    assert len(attempts) == 2


async def test_validate_connection_ssl_connector_error(hass: HomeAssistant) -> None:
    """Test ClientConnectorError with SSL cause maps to SSLCertificateError."""
    from aiohttp.client_exceptions import ClientConnectorSSLError

    from custom_components.unraid.config_flow import SSLCertificateError

    flow = ConfigFlow()
    flow.hass = hass

    api_client = AsyncMock()
    api_client.test_connection = AsyncMock(
        side_effect=ClientConnectorSSLError(MagicMock(), OSError("cert invalid"))
    )

    with pytest.raises(SSLCertificateError):
        await flow._validate_connection(api_client, "unraid.local")


async def test_handle_generic_error_maps_http_auth_status(
    hass: HomeAssistant,
) -> None:
    """Test the generic error helper maps 401/403 responses to invalid auth."""
    from custom_components.unraid.config_flow import InvalidAuthError

    flow = ConfigFlow()
    flow.hass = hass

    err = aiohttp.ClientResponseError(
        request_info=None, history=(), status=401, message="Unauthorized"
    )
    with pytest.raises(InvalidAuthError):
        flow._handle_generic_error(err)


async def test_user_step_omits_docker_monitoring_and_defaults_options(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """User setup omits Docker and VM toggles and defaults them in options."""
    form_result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert form_result["type"] is FlowResultType.FORM
    schema_keys = {str(k) for k in form_result["data_schema"].schema}
    assert CONF_ENABLE_DOCKER_MONITORING not in schema_keys
    assert CONF_ENABLE_VM_MONITORING not in schema_keys

    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        create_result = await hass.config_entries.flow.async_configure(
            form_result["flow_id"],
            {CONF_HOST: "unraid.local", CONF_API_KEY: "valid-api-key"},
        )

    assert create_result["type"] is FlowResultType.CREATE_ENTRY
    entry = create_result["result"]
    assert entry.options[CONF_ENABLE_DOCKER_MONITORING] is (
        DEFAULT_ENABLE_DOCKER_MONITORING
    )
    assert entry.options[CONF_ENABLE_VM_MONITORING] is DEFAULT_ENABLE_VM_MONITORING
    assert CONF_ENABLE_DOCKER_MONITORING not in entry.data
    assert CONF_ENABLE_VM_MONITORING not in entry.data


async def test_options_flow_docker_monitoring_order_default_and_persistence(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """Options flow orders Docker and VM toggles, defaults True, saves False."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    schema_keys = list(result["data_schema"].schema)
    schema_key_names = [str(k) for k in schema_keys]
    assert CONF_ENABLE_DOCKER_MONITORING in schema_key_names
    assert CONF_ENABLE_CONTAINER_UPDATES in schema_key_names
    assert CONF_ENABLE_VM_MONITORING in schema_key_names
    assert schema_key_names.index(
        CONF_ENABLE_DOCKER_MONITORING
    ) < schema_key_names.index(CONF_ENABLE_CONTAINER_UPDATES)
    assert schema_key_names.index(
        CONF_ENABLE_CONTAINER_UPDATES
    ) < schema_key_names.index(CONF_ENABLE_VM_MONITORING)

    docker_marker = next(
        k for k in schema_keys if str(k) == CONF_ENABLE_DOCKER_MONITORING
    )
    vm_marker = next(k for k in schema_keys if str(k) == CONF_ENABLE_VM_MONITORING)
    assert docker_marker.default() is True
    assert vm_marker.default() is True

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ENABLE_DOCKER_MONITORING: False,
            CONF_ENABLE_VM_MONITORING: False,
        },
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_ENABLE_DOCKER_MONITORING] is False
    assert entry.options[CONF_ENABLE_CONTAINER_UPDATES] is True
    assert entry.options[CONF_ENABLE_VM_MONITORING] is False


async def test_reauth_and_reconfigure_do_not_add_docker_monitoring_to_data(
    hass: HomeAssistant, mock_setup_entry: None, mock_api_client: MagicMock
) -> None:
    """Reauth and reconfigure do not write Docker or VM monitoring to data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "old-key"},
        options={
            CONF_ENABLE_DOCKER_MONITORING: False,
            CONF_ENABLE_VM_MONITORING: False,
        },
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    reauth_init = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data={CONF_HOST: "unraid.local"},
    )
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        reauth_done = await hass.config_entries.flow.async_configure(
            reauth_init["flow_id"],
            {CONF_API_KEY: "new-api-key"},
        )
    assert reauth_done["type"] is FlowResultType.ABORT
    assert reauth_done["reason"] == "reauth_successful"
    assert CONF_ENABLE_DOCKER_MONITORING not in entry.data
    assert CONF_ENABLE_VM_MONITORING not in entry.data
    assert entry.options[CONF_ENABLE_DOCKER_MONITORING] is False
    assert entry.options[CONF_ENABLE_VM_MONITORING] is False

    reconf_init = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    with patch(
        "custom_components.unraid.config_flow.UnraidClient",
        return_value=mock_api_client,
    ):
        reconf_done = await hass.config_entries.flow.async_configure(
            reconf_init["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_API_KEY: "new-key"},
        )
    assert reconf_done["type"] is FlowResultType.ABORT
    assert reconf_done["reason"] == "reconfigure_successful"
    assert CONF_ENABLE_DOCKER_MONITORING not in entry.data
    assert CONF_ENABLE_VM_MONITORING not in entry.data
    assert entry.options[CONF_ENABLE_DOCKER_MONITORING] is False
    assert entry.options[CONF_ENABLE_VM_MONITORING] is False


async def test_options_flow_ups_monitoring_toggle_default_and_persistence(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """The UPS monitoring toggle follows the VM toggle, defaults True, saves False."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={},
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema_keys = list(result["data_schema"].schema)
    schema_key_names = [str(k) for k in schema_keys]
    assert schema_key_names.index(CONF_ENABLE_VM_MONITORING) < (
        schema_key_names.index(CONF_ENABLE_UPS_MONITORING)
    )
    ups_marker = next(k for k in schema_keys if str(k) == CONF_ENABLE_UPS_MONITORING)
    assert ups_marker.default() is True

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ENABLE_UPS_MONITORING: False}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_ENABLE_UPS_MONITORING] is False


async def test_options_flow_hides_ups_fields_and_keeps_values_when_disabled(
    hass: HomeAssistant, mock_setup_entry: None
) -> None:
    """UPS fields are hidden when UPS monitoring is off, and keep saved values."""

    @dataclass
    class MockSystemData:
        ups_devices: list

    @dataclass
    class MockRuntimeData:
        system_coordinator: MagicMock

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options={
            CONF_ENABLE_UPS_MONITORING: False,
            CONF_UPS_CAPACITY_VA: 1000,
            CONF_UPS_NOMINAL_POWER: 800,
        },
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)
    mock_coordinator = MagicMock()
    mock_coordinator.data = MockSystemData(
        ups_devices=[UPSDevice(id="ups:1", name="APC")]
    )
    entry.runtime_data = MockRuntimeData(system_coordinator=mock_coordinator)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema_key_names = [str(k) for k in result["data_schema"].schema]
    assert CONF_UPS_CAPACITY_VA not in schema_key_names
    assert CONF_UPS_NOMINAL_POWER not in schema_key_names

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ENABLE_UPS_MONITORING: False}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_UPS_CAPACITY_VA] == 1000
    assert entry.options[CONF_UPS_NOMINAL_POWER] == 800


@pytest.mark.parametrize(
    ("saved_options", "expected_ups_options"),
    [
        (
            {CONF_UPS_CAPACITY_VA: 1500, CONF_UPS_NOMINAL_POWER: 900},
            {CONF_UPS_CAPACITY_VA: 1500, CONF_UPS_NOMINAL_POWER: 900},
        ),
        ({}, {}),
    ],
)
async def test_options_flow_keeps_ups_values_when_no_ups_detected(
    hass: HomeAssistant,
    mock_setup_entry: None,
    saved_options: dict[str, int],
    expected_ups_options: dict[str, int],
) -> None:
    """Saving options with no UPS detected keeps saved UPS values, adds none."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="tower",
        data={CONF_HOST: "unraid.local", CONF_API_KEY: "key"},
        options=saved_options,
        unique_id="test-uuid",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    schema_key_names = [str(k) for k in result["data_schema"].schema]
    assert CONF_UPS_CAPACITY_VA not in schema_key_names
    assert CONF_UPS_NOMINAL_POWER not in schema_key_names

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ENABLE_UPS_MONITORING: True}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    for key in (CONF_UPS_CAPACITY_VA, CONF_UPS_NOMINAL_POWER):
        assert entry.options.get(key) == expected_ups_options.get(key)
