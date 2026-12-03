"""Home Assistant actions for MiniPBX."""

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .api import CALL_TARGET, MiniPbxError
from .const import CONF_CALL_TOKEN, DOMAIN

SERVICE_START_CALL = "start_call"
START_CALL_SCHEMA = vol.Schema(
    {vol.Required("config_entry"): str, vol.Required("target_extension"): str}
)


@callback
def async_register_actions(hass: HomeAssistant) -> None:
    """Expose the internal call action across all MiniPBX instances."""

    async def async_start_call(call: ServiceCall) -> ServiceResponse:
        entry = hass.config_entries.async_get_entry(call.data["config_entry"])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="call_entry_unavailable"
            )
        if not (token := entry.data.get(CONF_CALL_TOKEN)):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="call_key_missing"
            )
        target = call.data["target_extension"].strip()
        if not CALL_TARGET.fullmatch(target):
            entity = er.async_get(hass).async_get(target)
            extension_prefix = f"{entry.entry_id}_extension_"
            if (
                entity is None
                or entity.domain != "sensor"
                or entity.platform != DOMAIN
                or entity.config_entry_id != entry.entry_id
                or not entity.unique_id.startswith(extension_prefix)
            ):
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="call_invalid_target"
                )
            target = entity.unique_id.removeprefix(extension_prefix)
        try:
            return await entry.runtime_data.async_start_call(token, target)
        except MiniPbxError as err:
            code = str(err)
            error_class = (
                HomeAssistantError
                if code in {"call_uncertain", "tls_error"}
                else ServiceValidationError
            )
            raise error_class(translation_domain=DOMAIN, translation_key=code) from None

    hass.services.async_register(
        DOMAIN,
        SERVICE_START_CALL,
        async_start_call,
        schema=START_CALL_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
