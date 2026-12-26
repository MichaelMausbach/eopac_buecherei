"""Config Flow für die eOPAC Bücherei Integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant

from .const import CONF_DISPLAY_NAME, CONF_LIBRARY, CONF_PASSWORD, CONF_USERNAME, DOMAIN
from .coordinator import EopacAuthError, EopacClient, EopacConnectionError

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LIBRARY): str,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Optional(CONF_DISPLAY_NAME): str,
    }
)


async def _validate_login(hass: HomeAssistant, data: dict[str, Any]) -> None:
    client = EopacClient(
        library=data[CONF_LIBRARY].strip().lower(),
        username=data[CONF_USERNAME].strip(),
        password=data[CONF_PASSWORD],
    )
    try:
        await hass.async_add_executor_job(client.fetch)
    finally:
        await hass.async_add_executor_job(client.close)


class EopacConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handhabt das Einrichten eines Leserkontos."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            library = user_input[CONF_LIBRARY].strip().lower()
            username = user_input[CONF_USERNAME].strip()
            user_input[CONF_LIBRARY] = library
            user_input[CONF_USERNAME] = username

            unique_id = f"{library}_{username}"
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            try:
                await _validate_login(self.hass, user_input)
            except EopacAuthError:
                errors["base"] = "invalid_auth"
            except EopacConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unerwarteter Fehler beim Login-Test")
                errors["base"] = "unknown"
            else:
                title = user_input.get(CONF_DISPLAY_NAME) or f"Bücherei {library} ({username})"
                return self.async_create_entry(title=title, data=user_input)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Wird aufgerufen, wenn der Login nicht mehr funktioniert (z.B. Passwort geändert)."""
        self._reauth_entry_id = self.context.get("entry_id")
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self.hass.config_entries.async_get_entry(self._reauth_entry_id)

        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            try:
                await _validate_login(self.hass, data)
            except EopacAuthError:
                errors["base"] = "invalid_auth"
            except EopacConnectionError:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(entry, data=data)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )
