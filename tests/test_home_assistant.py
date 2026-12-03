"""Test MiniPBX through the Home Assistant config entry and entity lifecycle."""

import asyncio
import json

import pytest
from aiohttp import FormData
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import (
    CONF_API_TOKEN,
    CONF_NAME,
    CONF_URL,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.minipbx.config_flow import CA_FILE, REMOVE_CA
from custom_components.minipbx.const import (
    CONF_CA,
    COUNT_FIELDS,
    DOMAIN,
    UPDATE_INTERVAL,
)

from .conftest import OTHER_TOKEN, TOKEN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def config_data(pbx, title="Test PBX"):
    return {
        CONF_NAME: title,
        CONF_URL: pbx.url,
        CONF_API_TOKEN: pbx.token,
        CONF_CA: pbx.ca_pem.decode(),
    }


def make_entry(hass, pbx, title="Test PBX"):
    entry = MockConfigEntry(
        domain=DOMAIN, title=title, unique_id=pbx.url, data=config_data(pbx, title)
    )
    entry.add_to_hass(hass)
    return entry


def state_of(hass, entry, key, platform="sensor"):
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id
    return hass.states.get(entity_id).state


async def upload(hass, hass_client, contents, filename):
    """Use Home Assistant's actual multipart upload endpoint."""
    assert await async_setup_component(hass, "file_upload", {})
    client = await hass_client()
    form = FormData()
    form.add_field("file", contents, filename=filename)
    response = await client.post("/api/file_upload", data=form)
    assert response.status == 200
    return (await response.json())["file_id"]


async def test_ui_upload_reconfigure_and_reauth(hass, hass_client, pbx_factory, caplog):
    pbx = await pbx_factory()
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    options = {CONF_NAME: "Test PBX", CONF_URL: pbx.url}

    file_id = await upload(hass, hass_client, pbx.ca_der, "root.cer")
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {**options, CONF_API_TOKEN: "fixture-wrong-key", CA_FILE: file_id},
    )
    assert result["errors"] == {"base": "invalid_auth"}
    assert "fixture-wrong-key" not in repr(result)
    assert "fixture-wrong-key" not in caplog.text

    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**options, CONF_API_TOKEN: TOKEN, CA_FILE: file_id}
    )
    assert result["errors"] == {"base": "invalid_ca"}

    file_id = await upload(hass, hass_client, pbx.ca_der, "root.cer")
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**options, CONF_API_TOKEN: TOKEN, CA_FILE: file_id}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_CA] == pbx.ca_pem.decode()

    duplicate = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        duplicate["flow_id"],
        {**options, CONF_URL: pbx.url + "/", CONF_API_TOKEN: TOKEN},
    )
    assert result["reason"] == "already_configured"

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_active_calls"
    )
    pbx.token = OTHER_TOKEN
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    reauth = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [item["context"]["source"] for item in reauth] == ["reauth"]
    result = await hass.config_entries.flow.async_configure(
        reauth[0]["flow_id"], {CONF_API_TOKEN: OTHER_TOKEN}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_API_TOKEN] == OTHER_TOKEN

    new_pbx = await pbx_factory()
    new_pbx.payload["active_calls"] = 7
    edit = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    change = {CONF_NAME: "Renamed PBX", CONF_URL: new_pbx.url}
    result = await hass.config_entries.flow.async_configure(edit["flow_id"], change)
    assert result["errors"] == {"base": "new_token_required"}
    result = await hass.config_entries.flow.async_configure(
        edit["flow_id"], {**options, REMOVE_CA: True}
    )
    assert result["errors"] == {"base": "tls_error"}
    assert entry.data[CONF_CA] == pbx.ca_pem.decode()
    assert entry.data[CONF_API_TOKEN] == OTHER_TOKEN

    file_id = await upload(hass, hass_client, new_pbx.ca_pem, "root.pem")
    result = await hass.config_entries.flow.async_configure(
        edit["flow_id"], {**change, CONF_API_TOKEN: TOKEN, CA_FILE: file_id}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert entry.title == "Renamed PBX"
    assert entry.data == config_data(new_pbx, "Renamed PBX")
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert device.name == "Renamed PBX"
    assert device.configuration_url == new_pbx.url
    assert hass.states.get(entity_id).state == "7"


async def test_two_entries_polling_failure_recovery_and_diagnostics(
    hass, hass_client, pbx_factory, caplog
):
    first, second = await pbx_factory(), await pbx_factory(OTHER_TOKEN)
    second.payload["active_calls"] = 9
    a = make_entry(hass, first, "Example PBX A")
    b = make_entry(hass, second, "Example PBX B")
    assert await asyncio.gather(
        hass.config_entries.async_setup(a.entry_id),
        hass.config_entries.async_setup(b.entry_id),
    ) == [True, True]
    await hass.async_block_till_done()
    assert a.runtime_data is not b.runtime_data
    registry = dr.async_get(hass)
    assert (
        len(
            {
                registry.async_get_device_by_identifier(
                    (DOMAIN, entry.entry_id), entry.entry_id
                ).id
                for entry in (a, b)
            }
        )
        == 2
    )

    assert state_of(hass, a, "online", "binary_sensor") == STATE_ON
    assert state_of(hass, a, "active_calls") == "1"
    assert state_of(hass, a, "waiting_calls") == "0"
    assert state_of(hass, b, "active_calls") == "9"
    for number, expected in first.payload["extensions"].items():
        assert state_of(hass, a, f"extension_{number}") == expected
        assert state_of(hass, b, f"extension_{number}") == expected
    assert first.requested_auth == [f"Bearer {TOKEN}"]
    assert second.requested_auth == [f"Bearer {OTHER_TOKEN}"]
    assert a.runtime_data.update_interval == UPDATE_INTERVAL
    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(first.requested_auth) == len(second.requested_auth) == 2

    first.status = 503
    await a.runtime_data.async_refresh()
    assert state_of(hass, a, "online", "binary_sensor") == STATE_OFF
    for field in (*COUNT_FIELDS, "extension_11", "extension_21", "extension_31"):
        assert state_of(hass, a, field) == STATE_UNAVAILABLE
    assert state_of(hass, b, "active_calls") == "9"

    assert await async_setup_component(hass, "diagnostics", {})
    result = await get_diagnostics_for_config_entry(hass, hass_client, a)
    assert result == {
        "uses_custom_ca": True,
        "update_interval_seconds": 30,
        "last_update_success": False,
    }
    diagnostics = json.dumps(result)
    for value in (TOKEN, OTHER_TOKEN, first.url, "Example PBX A", "BEGIN CERTIFICATE"):
        assert value not in diagnostics
    for value in (TOKEN, OTHER_TOKEN):
        assert value not in caplog.text

    first.status = 200
    first.payload["extensions"] = {"11": "available", "41": "offline"}
    await a.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state_of(hass, a, "online", "binary_sensor") == STATE_ON
    assert state_of(hass, a, "extension_21") == STATE_UNAVAILABLE
    assert state_of(hass, a, "extension_41") == "offline"
    assert state_of(hass, a, "waiting_calls") == "0"

    first.payload["online"] = False
    await a.runtime_data.async_refresh()
    assert state_of(hass, a, "online", "binary_sensor") == STATE_OFF
    assert state_of(hass, a, "active_calls") == STATE_UNAVAILABLE
    assert await hass.config_entries.async_unload(a.entry_id)
    assert a.state is ConfigEntryState.NOT_LOADED
    assert b.state is ConfigEntryState.LOADED


async def test_first_refresh_retries_503(hass, pbx_factory):
    pbx = await pbx_factory()
    pbx.status = 503
    entry = make_entry(hass, pbx)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
