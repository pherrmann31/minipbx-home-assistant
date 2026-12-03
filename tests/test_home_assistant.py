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
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.minipbx.config_flow import CA_FILE, REMOVE_CA, REMOVE_CALL_TOKEN
from custom_components.minipbx.const import (
    CONF_CA,
    CONF_CALL_TOKEN,
    COUNT_FIELDS,
    DOMAIN,
    UPDATE_INTERVAL,
)

from .conftest import CALL_TOKEN, OTHER_CALL_TOKEN, OTHER_TOKEN, TOKEN, make_details

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def config_data(pbx, title="Test PBX"):
    data = {
        CONF_NAME: title,
        CONF_URL: pbx.url,
        CONF_API_TOKEN: pbx.token,
        CONF_CA: pbx.ca_pem.decode(),
    }
    if pbx.call_token:
        data[CONF_CALL_TOKEN] = pbx.call_token
    return data


def make_entry(hass, pbx, title="Test PBX"):
    entry = MockConfigEntry(
        domain=DOMAIN, title=title, unique_id=pbx.url, data=config_data(pbx, title)
    )
    entry.add_to_hass(hass)
    return entry


def entity_state(hass, entry, key, platform="sensor"):
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id
    return hass.states.get(entity_id)


def state_of(hass, entry, key, platform="sensor"):
    return entity_state(hass, entry, key, platform).state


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
        flow["flow_id"],
        {
            **options,
            CONF_API_TOKEN: TOKEN,
            CONF_CALL_TOKEN: CALL_TOKEN,
            CA_FILE: file_id,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_CA] == pbx.ca_pem.decode()
    assert entry.data[CONF_CALL_TOKEN] == CALL_TOKEN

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
    assert entry.data[CONF_CALL_TOKEN] == CALL_TOKEN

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
    assert not pbx.call_requests and not new_pbx.call_requests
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


async def test_extended_entities_and_legacy_ids_survive_reload(hass, pbx_factory):
    pbx = await pbx_factory()
    entry = make_entry(hass, pbx)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    legacy = {
        key: entity_state(hass, entry, key).entity_id
        for key in (*COUNT_FIELDS, "extension_11")
    }
    assert state_of(hass, entry, "active_channels") == STATE_UNAVAILABLE
    assert "extension_name" not in entity_state(hass, entry, "extension_11").attributes

    pbx.details_status = 200
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    for key, entity_id in legacy.items():
        assert entity_state(hass, entry, key).entity_id == entity_id
    assert state_of(hass, entry, "active_channels") == "3"
    assert state_of(hass, entry, "calls_processed_since_start") == "240"
    extension = entity_state(hass, entry, "extension_11")
    assert extension.state == "available"
    assert extension.attributes["extension_name"] == "Phone 11"
    assert extension.attributes["active_channels"] == 2
    queue = entity_state(hass, entry, "queue_support_waiting_calls")
    assert queue.state == "0"
    assert queue.attributes["queue_name"] == "Support"
    assert state_of(hass, entry, "queue_sales_waiting_calls") == STATE_UNAVAILABLE

    pbx.details_payload = make_details(pbx.payload)
    pbx.details_payload["active_channels"] = None
    pbx.details_payload["extensions"][0]["active_channels"] = None
    pbx.details_payload["queues"] = [
        {"id": "finance", "name": "Finance", "waiting_calls": 3}
    ]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state_of(hass, entry, "active_channels") == STATE_UNAVAILABLE
    assert (
        entity_state(hass, entry, "extension_11").attributes["active_channels"] is None
    )
    assert state_of(hass, entry, "queue_support_waiting_calls") == STATE_UNAVAILABLE
    assert state_of(hass, entry, "queue_finance_waiting_calls") == "3"

    pbx.details_status = 503
    await entry.runtime_data.async_refresh()
    assert state_of(hass, entry, "active_calls") == STATE_UNAVAILABLE
    assert state_of(hass, entry, "queue_finance_waiting_calls") == STATE_UNAVAILABLE
    assert state_of(hass, entry, "extension_11") == STATE_UNAVAILABLE
    assert pbx.requested_auth == [f"Bearer {TOKEN}"]


async def test_configure_optional_call_key_without_sending_a_call(hass, pbx_factory):
    pbx = await pbx_factory()
    entry = make_entry(hass, pbx)
    form = {CONF_NAME: entry.title, CONF_URL: pbx.url}

    async def open_reconfigure():
        return await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
        )

    flow = await open_reconfigure()
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**form, CONF_CALL_TOKEN: TOKEN}
    )
    assert result["errors"] == {"base": "same_call_token"}
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**form, CONF_CALL_TOKEN: CALL_TOKEN}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_CALL_TOKEN] == CALL_TOKEN
    assert entry.data[CONF_API_TOKEN] == TOKEN

    flow = await open_reconfigure()
    assert CALL_TOKEN not in repr(flow)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], form)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_CALL_TOKEN] == CALL_TOKEN

    # Remove the optional key while retaining the read key and CA.
    flow = await open_reconfigure()
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**form, REMOVE_CALL_TOKEN: True}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert CONF_CALL_TOKEN not in entry.data
    assert entry.data[CONF_CA] == pbx.ca_pem.decode()
    assert pbx.call_requests == []
    assert set(pbx.detail_requests + pbx.requested_auth) == {f"Bearer {TOKEN}"}


async def test_action_selects_installation_and_redacts_keys(
    hass, hass_client, pbx_factory, caplog
):
    first, second = await pbx_factory(), await pbx_factory(OTHER_TOKEN)
    first.call_token, second.call_token = CALL_TOKEN, OTHER_CALL_TOKEN
    a, b = (
        make_entry(hass, first, "Example PBX A"),
        make_entry(hass, second, "Example PBX B"),
    )
    assert await asyncio.gather(
        hass.config_entries.async_setup(a.entry_id),
        hass.config_entries.async_setup(b.entry_id),
    ) == [True, True]
    await hass.async_block_till_done()

    description = (await async_get_all_descriptions(hass))[DOMAIN]["start_call"]
    assert description["response"] == {"optional": True}
    assert description["fields"]["config_entry"]["selector"] == {
        "config_entry": {"integration": DOMAIN}
    }
    translations = await async_get_translations(hass, "de", "services", {DOMAIN})
    assert (
        translations["component.minipbx.services.start_call.name"]
        == "Internen Anruf starten"
    )

    async def start(entry_id, target="21"):
        return await hass.services.async_call(
            DOMAIN,
            "start_call",
            {"config_entry": entry_id, "target_extension": target},
            blocking=True,
            return_response=True,
        )

    with pytest.raises(ServiceValidationError) as error:
        await start(b.entry_id, entity_state(hass, a, "extension_21").entity_id)
    assert error.value.translation_key == "call_invalid_target"
    assert not first.call_requests and not second.call_requests

    response = await start(b.entry_id, entity_state(hass, b, "extension_21").entity_id)
    assert response["status"] == "submitted"
    assert response["request_id"] == second.call_requests[0][3]["request_id"]
    assert second.call_requests[0][0] == f"Bearer {OTHER_CALL_TOKEN}"
    assert second.call_requests[0][3]["target"] == "21"
    assert first.call_requests == []
    assert second.requested_auth == [f"Bearer {OTHER_TOKEN}"]

    second.call_status = 401
    with pytest.raises(ServiceValidationError) as error:
        await start(b.entry_id)
    assert error.value.translation_key == "call_invalid_auth"
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert state_of(hass, b, "active_calls") == "1"
    assert len(second.call_requests) == 2

    second.call_status, second.call_outcome = 202, "uncertain"
    with pytest.raises(HomeAssistantError) as error:
        await start(b.entry_id)
    assert error.value.translation_key == "call_uncertain"
    assert len(second.call_requests) == 3

    assert await async_setup_component(hass, "diagnostics", {})
    diagnostics = json.dumps(
        await get_diagnostics_for_config_entry(hass, hass_client, b)
    )
    for value in (TOKEN, OTHER_TOKEN, CALL_TOKEN, OTHER_CALL_TOKEN):
        assert value not in diagnostics
        assert value not in caplog.text
        assert value not in str(error.value)

    with pytest.raises(ServiceValidationError) as error:
        await start("missing-entry")
    assert error.value.translation_key == "call_entry_unavailable"

    no_call = await pbx_factory()
    c = make_entry(hass, no_call, "Read-only PBX")
    assert await hass.config_entries.async_setup(c.entry_id)
    with pytest.raises(ServiceValidationError) as error:
        await start(c.entry_id)
    assert error.value.translation_key == "call_key_missing"
    assert not no_call.call_requests
