"""Test detail polling, compatibility and outgoing calls on loopback HTTPS."""

import asyncio
import re

import aiohttp
import pytest

from custom_components.minipbx import api
from custom_components.minipbx.api import MiniPbxError

from .conftest import CALL_TOKEN, TOKEN, client_for, make_details


async def test_details_without_redundant_request(session, pbx_factory):
    pbx = await pbx_factory()
    pbx.details_status = 200
    client = client_for(session, pbx)
    snapshot = await client.async_get_status()
    assert snapshot.counts["active_calls"] == 1
    assert snapshot.counts["active_channels"] == 3
    assert snapshot.counts["calls_processed_since_start"] == 240
    assert snapshot.extensions["21"] == "registered"
    assert snapshot.extension_details["11"].name == "Phone 11"
    assert snapshot.extension_details["11"].active_channels == 2
    assert snapshot.queues["support"].waiting_calls == 0
    assert snapshot.queues["sales"].waiting_calls is None
    assert pbx.detail_requests == [f"Bearer {TOKEN}"]
    assert pbx.requested_auth == []


async def test_only_404_falls_back_and_is_remembered(session, pbx_factory):
    pbx = await pbx_factory()
    client = client_for(session, pbx)
    for _ in range(2):
        snapshot = await client.async_get_status()
        assert "active_channels" not in snapshot.counts
        assert snapshot.counts["waiting_calls"] == 0
        assert not snapshot.extension_details and not snapshot.queues
    assert pbx.detail_requests == [f"Bearer {TOKEN}"]
    assert pbx.requested_auth == [f"Bearer {TOKEN}"] * 2


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "invalid_auth"), (503, "service_unavailable"), (500, "unexpected_status")],
)
async def test_details_failure_does_not_fall_back(session, pbx_factory, status, code):
    pbx = await pbx_factory()
    pbx.details_status = status
    with pytest.raises(MiniPbxError, match=f"^{code}$"):
        await client_for(session, pbx).async_get_status()
    assert pbx.requested_auth == []


@pytest.mark.parametrize(
    "bad_field", ["summary", "active_channels", "extensions", "queues"]
)
async def test_invalid_details_does_not_fall_back(session, pbx_factory, bad_field):
    pbx = await pbx_factory()
    pbx.details_status = 200
    pbx.details_payload = make_details(pbx.payload)
    pbx.details_payload[bad_field] = False
    with pytest.raises(MiniPbxError, match="^invalid_response$"):
        await client_for(session, pbx).async_get_status()
    assert pbx.requested_auth == []


@pytest.mark.parametrize("duplicate", [False, True])
async def test_call_contract_and_unique_ids(session, pbx_factory, duplicate):
    pbx = await pbx_factory()
    pbx.call_token = CALL_TOKEN
    pbx.call_duplicate = duplicate
    client = client_for(session, pbx)
    first = await client.async_start_call(CALL_TOKEN, "21")
    second = await client.async_start_call(CALL_TOKEN, "21")

    assert first["status"] == second["status"] == "submitted"
    assert first["duplicate"] is second["duplicate"] is duplicate
    assert first["request_id"] != second["request_id"]
    assert len(pbx.call_requests) == 2
    for result, (authorization, header, content_type, payload) in zip(
        (first, second), pbx.call_requests, strict=True
    ):
        assert authorization == f"Bearer {CALL_TOKEN}"
        assert header == "1"
        assert content_type == "application/json"
        assert payload == {"target": "21", "request_id": result["request_id"]}
        assert re.fullmatch(r"[a-zA-Z0-9_-]{16,64}", payload["request_id"])
    assert not pbx.requested_auth and not pbx.detail_requests


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "call_invalid_auth"),
        (403, "call_rejected"),
        (404, "call_unsupported"),
        (409, "call_extension_unavailable"),
        (422, "call_invalid_target"),
        (429, "call_rate_limited"),
        (503, "call_service_unavailable"),
        (500, "call_uncertain"),
    ],
)
async def test_call_http_errors_are_redacted_and_not_retried(
    session, pbx_factory, status, code
):
    pbx = await pbx_factory()
    pbx.call_token = CALL_TOKEN
    pbx.call_status = status
    with pytest.raises(MiniPbxError, match=f"^{code}$"):
        await client_for(session, pbx).async_start_call(CALL_TOKEN, "21")
    assert len(pbx.call_requests) == 1


@pytest.mark.parametrize("outcome", ["uncertain", "unexpected"])
async def test_uncertain_call_is_never_retried(session, pbx_factory, outcome):
    pbx = await pbx_factory()
    pbx.call_token = CALL_TOKEN
    pbx.call_outcome = outcome
    with pytest.raises(MiniPbxError, match="^call_uncertain$"):
        await client_for(session, pbx).async_start_call(CALL_TOKEN, "21")
    assert len(pbx.call_requests) == 1


async def test_call_timeout_after_dispatch_is_never_retried(
    session, pbx_factory, monkeypatch
):
    pbx = await pbx_factory()
    pbx.call_token = CALL_TOKEN
    pbx.call_wait = asyncio.Event()
    monkeypatch.setattr(api, "TIMEOUT", aiohttp.ClientTimeout(total=0.5))
    try:
        with pytest.raises(MiniPbxError, match="^call_uncertain$"):
            await client_for(session, pbx).async_start_call(CALL_TOKEN, "21")
        assert len(pbx.call_requests) == 1
    finally:
        pbx.call_wait.set()


async def test_invalid_destination_is_rejected_without_request(session, pbx_factory):
    pbx = await pbx_factory()
    with pytest.raises(MiniPbxError, match="^call_invalid_target$"):
        await client_for(session, pbx).async_start_call(CALL_TOKEN, "+4900000000")
    assert pbx.call_requests == []


async def test_call_does_not_send_key_when_ca_is_wrong(session, pbx_factory):
    pbx = await pbx_factory()
    pbx.call_token = CALL_TOKEN
    unrelated = await pbx_factory()
    with pytest.raises(MiniPbxError, match="^tls_error$"):
        await client_for(session, pbx, ca=unrelated.ca_pem).async_start_call(
            CALL_TOKEN, "21"
        )
    assert pbx.call_requests == []
