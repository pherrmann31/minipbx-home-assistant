"""Share one polling result across all entities of a MiniPBX."""

import logging

from aiohttp import ClientSession, DummyCookieJar
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    CallResult,
    MiniPbxClient,
    MiniPbxError,
    MiniPbxStatus,
    create_tls_context,
)
from .const import CONF_CA, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type MiniPbxConfigEntry = ConfigEntry[MiniPbxCoordinator]


async def async_create_client(
    hass: HomeAssistant,
    session: ClientSession,
    origin: str,
    token: str,
    ca_pem: str | None,
) -> MiniPbxClient:
    """Load trust roots off the event loop."""
    tls = await hass.async_add_executor_job(create_tls_context, ca_pem)
    return MiniPbxClient(session, origin, token, tls)


class MiniPbxCoordinator(DataUpdateCoordinator[MiniPbxStatus]):
    """Poll a single MiniPBX instance."""

    def __init__(
        self, hass: HomeAssistant, entry: MiniPbxConfigEntry, client: MiniPbxClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self._client = client

    @classmethod
    async def async_create(
        cls, hass: HomeAssistant, entry: MiniPbxConfigEntry
    ) -> MiniPbxCoordinator:
        """Create the client using this entry's connection settings."""
        session = async_create_clientsession(hass, cookie_jar=DummyCookieJar())
        try:
            client = await async_create_client(
                hass,
                session,
                entry.data[CONF_URL],
                entry.data[CONF_API_TOKEN],
                entry.data.get(CONF_CA),
            )
        except MiniPbxError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from None
        return cls(hass, entry, client)

    async def async_start_call(self, token: str, target: str) -> CallResult:
        """Use this installation's verified connection for a single call request."""
        return await self._client.async_start_call(token, target)

    async def _async_update_data(self) -> MiniPbxStatus:
        try:
            return await self._client.async_get_status()
        except MiniPbxError as err:
            if str(err) == "invalid_auth":
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="invalid_auth"
                ) from None
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from None
