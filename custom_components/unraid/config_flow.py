"""Config flow for Unraid integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import aiohttp
import probatio as vol
from awesomeversion import AwesomeVersion
from homeassistant import config_entries
from homeassistant.config_entries import OptionsFlowWithReload
from homeassistant.const import CONF_API_KEY, CONF_HOST, CONF_PORT, CONF_SSL
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from unraid_api import MIN_API_VERSION, UnraidClient
from unraid_api.exceptions import (
    UnraidAuthenticationError,
    UnraidConnectionError,
    UnraidSSLError,
    UnraidTimeoutError,
)

from .const import (
    CONF_ENABLE_CONTAINER_UPDATES,
    CONF_ENABLE_DOCKER_MONITORING,
    CONF_ENABLE_UPS_MONITORING,
    CONF_ENABLE_VM_MONITORING,
    CONF_IGNORE_SSL,
    CONF_UPS_CAPACITY_VA,
    CONF_UPS_NOMINAL_POWER,
    DEFAULT_ENABLE_CONTAINER_UPDATES,
    DEFAULT_ENABLE_DOCKER_MONITORING,
    DEFAULT_ENABLE_UPS_MONITORING,
    DEFAULT_ENABLE_VM_MONITORING,
    DEFAULT_PORT,
    DEFAULT_UPS_CAPACITY_VA,
    DEFAULT_UPS_NOMINAL_POWER,
    DOMAIN,
    is_placeholder_uuid,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlowResult

_LOGGER = logging.getLogger(__name__)

MAX_HOSTNAME_LEN = 253
MIN_PORT = 1
MAX_PORT = 65535


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Unraid."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._server_uuid: str | None = None
        self._server_hostname: str | None = None
        self._use_ssl: bool = True  # HTTPS transport usage
        self._ignore_ssl: bool = False  # TLS certificate verification disabled

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,  # noqa: ARG004
    ) -> config_entries.OptionsFlow:
        """Return the options flow."""
        return UnraidOptionsFlowHandler()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # Validate inputs
            validation_errors = self._validate_inputs(user_input)
            if validation_errors:
                errors.update(validation_errors)
            else:
                # Try to connect to server
                try:
                    _LOGGER.debug(
                        "Testing connection to Unraid server: %s", user_input[CONF_HOST]
                    )
                    await self._test_connection(user_input)
                    _LOGGER.info(
                        "Successfully connected to Unraid server: %s",
                        user_input[CONF_HOST],
                    )
                except InvalidAuthError:
                    errors[CONF_API_KEY] = "invalid_auth"
                    _LOGGER.warning(
                        "Invalid authentication for %s", user_input[CONF_HOST]
                    )
                except CannotConnectError:
                    errors[CONF_HOST] = "cannot_connect"
                    _LOGGER.warning("Cannot connect to %s", user_input[CONF_HOST])
                except UnsupportedVersionError:
                    errors["base"] = "unsupported_version"
                    _LOGGER.warning("Unsupported version for %s", user_input[CONF_HOST])
                except Exception:  # pylint: disable=broad-except
                    _LOGGER.exception(
                        "Unexpected error connecting to %s", user_input[CONF_HOST]
                    )
                    errors["base"] = "unknown"

            # If no errors, create entry
            if not errors:
                # Use server UUID as unique ID (stable across hostname changes)
                # Fall back to host if UUID not available
                unique_id = self._server_uuid or user_input[CONF_HOST]
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                # Use server hostname as title (more readable than IP)
                title = self._server_hostname or user_input[CONF_HOST]

                _LOGGER.info(
                    "Creating config entry for %s (UUID: %s) port=%s ssl=%s "
                    "ignore_ssl=%s",
                    title,
                    unique_id,
                    user_input.get(CONF_PORT, DEFAULT_PORT),
                    self._use_ssl,
                    self._ignore_ssl,
                )
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_HOST: user_input[CONF_HOST],
                        CONF_PORT: user_input.get(CONF_PORT, DEFAULT_PORT),
                        CONF_API_KEY: user_input[CONF_API_KEY],
                        CONF_SSL: self._use_ssl,
                        CONF_IGNORE_SSL: self._ignore_ssl,
                    },
                    options={
                        CONF_ENABLE_DOCKER_MONITORING: DEFAULT_ENABLE_DOCKER_MONITORING,
                        CONF_ENABLE_CONTAINER_UPDATES: (
                            DEFAULT_ENABLE_CONTAINER_UPDATES
                        ),
                        CONF_ENABLE_VM_MONITORING: DEFAULT_ENABLE_VM_MONITORING,
                        CONF_ENABLE_UPS_MONITORING: DEFAULT_ENABLE_UPS_MONITORING,
                        CONF_UPS_CAPACITY_VA: DEFAULT_UPS_CAPACITY_VA,
                        CONF_UPS_NOMINAL_POWER: DEFAULT_UPS_NOMINAL_POWER,
                    },
                )

        # Show form with Host, Port, and API Key
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=MIN_PORT, max=MAX_PORT)
                ),
                vol.Required(CONF_API_KEY): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    def _validate_inputs(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Validate user inputs."""
        errors = {}

        # Host validation
        host = user_input.get(CONF_HOST, "").strip()
        if not host:
            errors[CONF_HOST] = "required"
        elif len(host) > MAX_HOSTNAME_LEN:
            errors[CONF_HOST] = "invalid_hostname"

        # API key validation
        api_key = user_input.get(CONF_API_KEY, "").strip()
        if not api_key:
            errors[CONF_API_KEY] = "required"

        return errors

    async def _test_connection(self, user_input: dict[str, Any]) -> None:
        """
        Test connection to Unraid server and validate version.

        The unraid-api library (>=1.6.0) handles SSL detection automatically:
        - Probes HTTP on http_port to discover SSL/TLS mode (No/Yes/Strict)
        - Follows redirects to HTTPS or myunraid.net endpoints
        - Raises UnraidConnectionError for unreachable non-default ports
        - Falls back to HTTPS on https_port for default port 80

        Connection strategy:
        1. Let the library probe and auto-detect via http_port
        2. If a certificate verification error is detected, retry once with
           verify_ssl=False to support self-signed certificates
        """
        host = user_input[CONF_HOST].strip()
        api_key = user_input[CONF_API_KEY].strip()
        port = user_input.get(CONF_PORT, DEFAULT_PORT)

        # Reset SSL state to default
        self._use_ssl = True
        self._ignore_ssl = False
        _LOGGER.debug(
            "Starting connectivity test for %s:%s (ssl=%s, ignore_ssl=%s)",
            host,
            port,
            self._use_ssl,
            self._ignore_ssl,
        )

        session = async_get_clientsession(self.hass, verify_ssl=True)

        # Let the library's HTTP probe discover the SSL/TLS mode.
        # Pass the user's port as http_port; library defaults https_port=443.
        api_client = UnraidClient(
            host=host,
            api_key=api_key,
            http_port=port,
            verify_ssl=True,
            session=session,
        )

        try:
            await self._validate_connection(api_client, host)
            _LOGGER.debug(
                "Initial connectivity test succeeded for %s:%s "
                "with TLS verification enabled",
                host,
                port,
            )
        except SSLCertificateError as err:
            _LOGGER.debug(
                "Expected certificate verification failure for %s:%s; "
                "retrying with verify_ssl=False: %s",
                host,
                port,
                err,
            )
            await api_client.close()
            session = async_get_clientsession(self.hass, verify_ssl=False)
            fallback_client = UnraidClient(
                host=host,
                api_key=api_key,
                http_port=port,
                verify_ssl=False,
                session=session,
            )
            try:
                await self._validate_connection(fallback_client, host)
                # Success with SSL verification disabled
                self._use_ssl = True
                self._ignore_ssl = True
                _LOGGER.info(
                    "Connected to %s with TLS verification disabled "
                    "due to self-signed certificate",
                    host,
                )
            except SSLCertificateError as fallback_err:
                _LOGGER.debug(
                    "Fallback retry with verify_ssl=False still failed certificate "
                    "validation for %s:%s: %s",
                    host,
                    port,
                    fallback_err,
                )
                msg = (
                    f"Cannot connect to {host} - TLS certificate validation failed "
                    "after fallback retry"
                )
                raise CannotConnectError(msg) from fallback_err
            except (
                InvalidAuthError,
                CannotConnectError,
                UnsupportedVersionError,
            ) as fallback_err:
                _LOGGER.debug(
                    "Fallback retry with verify_ssl=False failed for %s:%s: %s",
                    host,
                    port,
                    fallback_err,
                )
                raise fallback_err
            finally:
                await fallback_client.close()
        except Exception:
            await api_client.close()
            raise
        else:
            await api_client.close()

    async def _validate_connection(self, api_client: UnraidClient, host: str) -> None:
        """Validate connection, version, and fetch server info."""
        try:
            # Test connection
            await api_client.test_connection()

            # Get server UUID/hostname and check API version compatibility
            await self._fetch_server_info(api_client, host)

        except InvalidAuthError, CannotConnectError, UnsupportedVersionError:
            raise
        except UnraidAuthenticationError as err:
            msg = "Invalid API key or insufficient permissions"
            raise InvalidAuthError(msg) from err
        except UnraidSSLError as err:
            msg = f"SSL certificate error for {host}: {err}"
            raise SSLCertificateError(msg) from err
        except (UnraidConnectionError, UnraidTimeoutError) as err:
            msg = f"Cannot connect to {host} - {err}"
            raise CannotConnectError(msg) from err
        except aiohttp.ClientResponseError as err:
            self._handle_http_error(err, host)
        except aiohttp.ClientConnectorError as err:
            if isinstance(err, aiohttp.ClientSSLError):
                msg = f"SSL certificate error for {host}: {err}"
                raise SSLCertificateError(msg) from err
            msg = f"Cannot connect to {host} - {err}"
            raise CannotConnectError(msg) from err
        except aiohttp.ClientError as err:
            msg = f"Connection error: {err}"
            raise CannotConnectError(msg) from err
        except Exception as err:  # noqa: BLE001
            self._handle_generic_error(err)

    async def _fetch_server_info(self, api_client: UnraidClient, host: str) -> None:
        """
        Fetch server UUID and hostname for unique identification.

        Some systems (common AMI-based mini PCs) report a placeholder SMBIOS UUID
        that is not truly unique. When detected, the UUID is combined with the
        hostname to allow multiple servers to be configured.
        """
        # Use library's typed get_server_info() method
        server_info = await api_client.get_server_info()

        # Check API version compatibility (users can run any Unraid OS version
        # as long as the GraphQL API meets the minimum, upgradeable via Connect)
        api_version = server_info.api_version
        if not api_version or AwesomeVersion(api_version) < AwesomeVersion(
            MIN_API_VERSION
        ):
            msg = (
                f"API version {api_version or 'unknown'} is below minimum "
                f"required version {MIN_API_VERSION}"
            )
            raise UnsupportedVersionError(msg)

        uuid = server_info.uuid
        hostname = server_info.hostname or host

        if is_placeholder_uuid(uuid):
            _LOGGER.warning(
                "Detected placeholder SMBIOS UUID %s on %s; "
                "combining with hostname for unique identification",
                uuid,
                hostname,
            )
            self._server_uuid = f"{uuid}_{hostname}"
        else:
            self._server_uuid = uuid

        self._server_hostname = hostname

    def _handle_http_error(self, err: aiohttp.ClientResponseError, host: str) -> None:
        """Handle HTTP errors from API client."""
        if err.status in (401, 403):
            msg = "Invalid API key or insufficient permissions"
            raise InvalidAuthError(msg) from err
        msg = f"HTTP error {err.status}: {err.message}"
        raise CannotConnectError(msg) from err

    def _handle_generic_error(self, err: Exception) -> None:
        """Handle generic errors, mapping to appropriate exception types."""
        if isinstance(err, aiohttp.ClientResponseError) and err.status in (401, 403):
            msg = "Invalid API key or insufficient permissions"
            raise InvalidAuthError(msg) from err
        _LOGGER.exception("Unexpected error during connection test")
        raise CannotConnectError(f"Unexpected error: {err}") from err

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> ConfigFlowResult:
        """Handle reauth when API key becomes invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reauth confirmation - prompt for new API key."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            # Test the new API key with existing connection settings
            test_input = {
                CONF_HOST: reauth_entry.data[CONF_HOST],
                CONF_PORT: reauth_entry.data.get(CONF_PORT, DEFAULT_PORT),
                CONF_API_KEY: user_input[CONF_API_KEY],
            }

            try:
                await self._test_connection(test_input)

                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        **user_input,
                        CONF_SSL: self._use_ssl,
                        CONF_IGNORE_SSL: self._ignore_ssl,
                    },
                    reason="reauth_successful",
                )

            except InvalidAuthError:
                errors["base"] = "invalid_auth"
            except CannotConnectError:
                errors["base"] = "cannot_connect"
            except UnsupportedVersionError:
                errors["base"] = "unsupported_version"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected error during reauth")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
            description_placeholders={"host": reauth_entry.data[CONF_HOST]},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of the integration."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None:
            # Validate inputs
            validation_errors = self._validate_inputs(user_input)
            if validation_errors:
                errors.update(validation_errors)
            else:
                try:
                    await self._test_connection(user_input)

                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        data_updates={
                            **user_input,
                            CONF_SSL: self._use_ssl,
                            CONF_IGNORE_SSL: self._ignore_ssl,
                        },
                    )

                except InvalidAuthError:
                    errors["base"] = "invalid_auth"
                except CannotConnectError:
                    errors["base"] = "cannot_connect"
                except UnsupportedVersionError:
                    errors["base"] = "unsupported_version"
                except Exception:  # pylint: disable=broad-except
                    _LOGGER.exception("Unexpected error during reconfigure")
                    errors["base"] = "unknown"

        # Pre-fill form with existing values
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")
                    ): str,
                    vol.Required(
                        CONF_PORT,
                        default=reconfigure_entry.data.get(CONF_PORT, DEFAULT_PORT),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_PORT, max=MAX_PORT)),
                    vol.Required(CONF_API_KEY): str,
                }
            ),
            errors=errors,
        )


class UnraidOptionsFlowHandler(OptionsFlowWithReload):
    """Handle Unraid options flow with automatic reload on changes."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the init step to configure integration behaviour and UPS settings."""
        options = self.config_entry.options

        if user_input is not None:
            # The UPS fields are hidden when no UPS is found or UPS monitoring
            # is off. Keep their saved values, so that turning UPS monitoring
            # on again restores them.
            for key in (CONF_UPS_CAPACITY_VA, CONF_UPS_NOMINAL_POWER):
                if key not in user_input and key in options:
                    user_input[key] = options[key]
            return self.async_create_entry(title="", data=user_input)

        # Check if UPS devices are detected
        has_ups = False
        if (
            hasattr(self.config_entry, "runtime_data")
            and self.config_entry.runtime_data
        ):
            system_coordinator = self.config_entry.runtime_data.system_coordinator
            if system_coordinator.data and system_coordinator.data.ups_devices:
                has_ups = True

        # Build schema - UPS options only shown if UPS device is detected
        # Note: Polling intervals are not user-configurable per HA Core guidelines
        # Users can use homeassistant.update_entity service for custom refresh rates
        schema_dict: dict[vol.Marker, Any] = {}

        # General behavioural toggles (always shown, independent of hardware)
        schema_dict[
            vol.Optional(
                CONF_ENABLE_DOCKER_MONITORING,
                default=options.get(
                    CONF_ENABLE_DOCKER_MONITORING, DEFAULT_ENABLE_DOCKER_MONITORING
                ),
            )
        ] = bool
        schema_dict[
            vol.Optional(
                CONF_ENABLE_CONTAINER_UPDATES,
                default=options.get(
                    CONF_ENABLE_CONTAINER_UPDATES, DEFAULT_ENABLE_CONTAINER_UPDATES
                ),
            )
        ] = bool
        schema_dict[
            vol.Optional(
                CONF_ENABLE_VM_MONITORING,
                default=options.get(
                    CONF_ENABLE_VM_MONITORING, DEFAULT_ENABLE_VM_MONITORING
                ),
            )
        ] = bool
        ups_monitoring = bool(
            options.get(CONF_ENABLE_UPS_MONITORING, DEFAULT_ENABLE_UPS_MONITORING)
        )
        schema_dict[
            vol.Optional(CONF_ENABLE_UPS_MONITORING, default=ups_monitoring)
        ] = bool

        # UPS options only shown if UPS monitoring is on and a UPS is detected
        if ups_monitoring and has_ups:
            schema_dict[
                vol.Optional(
                    CONF_UPS_CAPACITY_VA,
                    default=options.get(CONF_UPS_CAPACITY_VA, DEFAULT_UPS_CAPACITY_VA),
                )
            ] = vol.All(vol.Coerce(int), vol.Range(min=0, max=100000))
            schema_dict[
                vol.Optional(
                    CONF_UPS_NOMINAL_POWER,
                    default=options.get(
                        CONF_UPS_NOMINAL_POWER, DEFAULT_UPS_NOMINAL_POWER
                    ),
                )
            ] = vol.All(vol.Coerce(int), vol.Range(min=0, max=100000))

        data_schema = vol.Schema(schema_dict)

        return self.async_show_form(
            step_id="init",
            data_schema=data_schema,
        )


class InvalidAuthError(HomeAssistantError):
    """Exception for invalid authentication."""


class CannotConnectError(HomeAssistantError):
    """Exception for cannot connect to server."""


class SSLCertificateError(CannotConnectError):
    """Exception for SSL certificate verification errors."""


class UnsupportedVersionError(HomeAssistantError):
    """Exception for unsupported version."""
