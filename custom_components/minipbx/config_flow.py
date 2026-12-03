"""Set up, reconfigure and reauthenticate a MiniPBX from Home Assistant."""

from typing import Any

import voluptuous as vol
from aiohttp import DummyCookieJar
from homeassistant import config_entries
from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.const import CONF_API_TOKEN, CONF_NAME, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import MAX_CA_BYTES, MiniPbxError, normalize_ca, normalize_origin
from .const import CONF_CA, CONF_CALL_TOKEN, DOMAIN
from .coordinator import async_create_client

CA_FILE = "ca_file"
REMOVE_CA = "remove_ca"
REMOVE_CALL_TOKEN = "remove_call_token"

_TEXT = selector.TextSelector()
_PASSWORD = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)
_FILE = selector.FileSelector(selector.FileSelectorConfig(accept=".pem,.cer,.crt,.der"))


def read_uploaded_ca(hass: HomeAssistant, file_id: str) -> str:
    """Consume the temporary Home Assistant upload off the event loop."""
    try:
        with process_uploaded_file(hass, file_id) as path, path.open("rb") as file:
            return normalize_ca(file.read(MAX_CA_BYTES + 1))
    except OSError, ValueError:
        raise MiniPbxError("invalid_ca") from None


def get_token(value: str) -> str:
    """Accept a nonempty ASCII bearer key without whitespace or controls."""
    token = value.strip()
    if not token or any(not 33 <= ord(char) <= 126 for char in token):
        raise MiniPbxError("invalid_token")
    return token


class MiniPbxConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Manage a MiniPBX configuration entry."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add a standalone MiniPBX."""
        return await self._async_connection_form("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Change the connection settings of an existing device."""
        return await self._async_connection_form(
            "reconfigure", user_input, self._get_reconfigure_entry()
        )

    async def _async_connection_form(
        self,
        step: str,
        user_input: dict[str, Any] | None,
        entry: config_entries.ConfigEntry | None = None,
    ) -> config_entries.ConfigFlowResult:
        existing = entry.data if entry else {}
        name = existing.get(CONF_NAME, "")
        address = existing.get(CONF_URL, "")
        errors = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            address = user_input[CONF_URL].strip()
            try:
                if not name:
                    raise MiniPbxError("invalid_name")
                origin = normalize_origin(address)
                self._async_abort_entries_match({CONF_URL: origin})
                new_token = user_input.get(CONF_API_TOKEN, "").strip()
                if not new_token and entry and origin != existing[CONF_URL]:
                    raise MiniPbxError("new_token_required")
                token = get_token(new_token or existing.get(CONF_API_TOKEN, ""))
                new_call_token = user_input.get(CONF_CALL_TOKEN, "").strip()
                remove_call_token = user_input.get(REMOVE_CALL_TOKEN, False)
                if new_call_token and remove_call_token:
                    raise MiniPbxError("conflicting_call_token")
                call_token = None
                if new_call_token:
                    try:
                        call_token = get_token(new_call_token)
                    except MiniPbxError:
                        raise MiniPbxError("invalid_call_token") from None
                elif not remove_call_token and origin == existing.get(CONF_URL):
                    call_token = existing.get(CONF_CALL_TOKEN)
                if call_token == token:
                    raise MiniPbxError("same_call_token")
                ca_pem = existing.get(CONF_CA)
                file_id = user_input.get(CA_FILE)
                remove_ca = user_input.get(REMOVE_CA, False)
                if remove_ca and file_id:
                    raise MiniPbxError("conflicting_ca")
                if remove_ca:
                    ca_pem = None
                if file_id:
                    ca_pem = await self.hass.async_add_executor_job(
                        read_uploaded_ca, self.hass, file_id
                    )
                await self._async_validate(origin, token, ca_pem)
            except MiniPbxError as err:
                errors["base"] = str(err)
            else:
                self._async_abort_entries_match({CONF_URL: origin})
                data = {CONF_NAME: name, CONF_URL: origin, CONF_API_TOKEN: token}
                if ca_pem is not None:
                    data[CONF_CA] = ca_pem
                if call_token is not None:
                    data[CONF_CALL_TOKEN] = call_token
                if entry:
                    if existing is not entry.data:
                        return self.async_abort(reason="configuration_changed")
                    return self.async_update_reload_and_abort(
                        entry, title=name, data=data, unique_id=origin
                    )
                await self.async_set_unique_id(origin)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=name, data=data)

        fields = {
            vol.Required(CONF_NAME, description={"suggested_value": name}): _TEXT,
            vol.Required(CONF_URL, description={"suggested_value": address}): _TEXT,
            (vol.Optional if entry else vol.Required)(CONF_API_TOKEN): _PASSWORD,
            vol.Optional(CONF_CALL_TOKEN): _PASSWORD,
            vol.Optional(CA_FILE): _FILE,
        }
        if entry:
            fields[vol.Optional(REMOVE_CA, default=False)] = selector.BooleanSelector()
            fields[vol.Optional(REMOVE_CALL_TOKEN, default=False)] = (
                selector.BooleanSelector()
            )
        return self.async_show_form(
            step_id=step, data_schema=vol.Schema(fields), errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Start the credential repair flow."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Validate a replacement key against the existing address and CA."""
        entry = self._get_reauth_entry()
        existing = entry.data
        errors = {}
        if user_input is not None:
            try:
                token = get_token(user_input[CONF_API_TOKEN])
                if token == existing.get(CONF_CALL_TOKEN):
                    raise MiniPbxError("same_call_token")
                await self._async_validate(
                    existing[CONF_URL], token, existing.get(CONF_CA)
                )
            except MiniPbxError as err:
                errors["base"] = str(err)
            else:
                if existing is not entry.data:
                    return self.async_abort(reason="configuration_changed")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_TOKEN: token}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_TOKEN): _PASSWORD}),
            errors=errors,
        )

    async def _async_validate(
        self, origin: str, token: str, ca_pem: str | None
    ) -> None:
        session = async_create_clientsession(
            self.hass, auto_cleanup=False, cookie_jar=DummyCookieJar()
        )
        try:
            client = await async_create_client(
                self.hass, session, origin, token, ca_pem
            )
            await client.async_get_status()
        finally:
            session.detach()
