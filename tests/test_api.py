"""Exercise HTTPS, protocol validation and transport failures without API mocks."""

import asyncio
import socket
import ssl

import pytest
from aiohttp import ClientSession

from custom_components.minipbx.api import (
    MiniPbxClient,
    MiniPbxError,
    MiniPbxStatus,
    create_tls_context,
    normalize_ca,
    normalize_origin,
)
from custom_components.minipbx.const import STATUS_PATH

from .conftest import OTHER_TOKEN, TOKEN, make_status


@pytest.fixture
async def session(socket_enabled):
    """Create a real aiohttp client."""
    async with ClientSession() as session:
        yield session


def client_for(session, pbx, *, token=None, url=None, ca=None):
    """Build a client against the given fixture."""
    return MiniPbxClient(
        session,
        url or pbx.url,
        token or pbx.token,
        create_tls_context(normalize_ca(pbx.ca_pem if ca is None else ca)),
    )


@pytest.mark.parametrize("encoding", ["ca_pem", "ca_der"])
async def test_real_https_success(session, pbx_factory, encoding):
    pbx = await pbx_factory()
    result = await client_for(
        session, pbx, ca=getattr(pbx, encoding)
    ).async_get_status()
    assert result == MiniPbxStatus.parse(make_status())
    assert pbx.requested_auth == [f"Bearer {TOKEN}"]


@pytest.mark.parametrize(
    ("http_status", "error"),
    [(401, "invalid_auth"), (503, "service_unavailable"), (500, "unexpected_status")],
)
async def test_http_errors(session, pbx_factory, http_status, error):
    pbx = await pbx_factory()
    pbx.status = http_status
    with pytest.raises(MiniPbxError, match=f"^{error}$"):
        await client_for(session, pbx).async_get_status()


async def test_refused_connection(session):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"https://127.0.0.1:{sock.getsockname()[1]}"
        client = MiniPbxClient(session, url, TOKEN, create_tls_context(None))
        with pytest.raises(MiniPbxError, match="^cannot_connect$"):
            await client.async_get_status()


@pytest.mark.parametrize(
    "failure", ["wrong_ca", "wrong_hostname", "expired", "system_roots"]
)
async def test_tls_rejects_before_sending_token(session, pbx_factory, failure):
    pbx = await pbx_factory(expired=failure == "expired")
    url = pbx.url
    ca_pem = normalize_ca(pbx.ca_pem)
    if failure == "wrong_ca":
        ca_pem = normalize_ca((await pbx_factory()).ca_der)
    elif failure == "wrong_hostname":
        # The certificate has a loopback IP SAN and a matching DNS common name.
        # The DNS name must still be rejected because there is no matching SAN.
        url = url.replace("127.0.0.1", "localhost")
    elif failure == "system_roots":
        ca_pem = None
    context = create_tls_context(ca_pem)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    with pytest.raises(MiniPbxError, match="^tls_error$"):
        await MiniPbxClient(session, url, TOKEN, context).async_get_status()
    assert not pbx.requested_auth


async def test_redirect_is_not_followed(session, pbx_factory):
    source = await pbx_factory()
    destination = await pbx_factory(OTHER_TOKEN)
    source.location = destination.url + STATUS_PATH
    with pytest.raises(MiniPbxError, match="^unexpected_status$"):
        await client_for(session, source).async_get_status()
    assert not destination.requested_auth


async def test_two_parallel_pbx(session, pbx_factory):
    first, second = await pbx_factory(), await pbx_factory(OTHER_TOKEN)
    second.payload["active_calls"] = 9
    a, b = await asyncio.gather(
        client_for(session, first).async_get_status(),
        client_for(session, second, ca=second.ca_der).async_get_status(),
    )
    assert (a.counts["active_calls"], b.counts["active_calls"]) == (1, 9)
    assert first.requested_auth == [f"Bearer {TOKEN}"]
    assert second.requested_auth == [f"Bearer {OTHER_TOKEN}"]


@pytest.mark.parametrize(
    "address",
    [
        "http://pbx.example.test",
        "https://x:y@pbx.example.test",
        "https://pbx.example.test/a",
        "https://pbx.example.test?x=1",
        "https://pbx.example.test/#",
        "https://pbx.example.test:0",
        "https://pbx.example.test:65536",
        "https://pbx.example.test/a/..",
        "https://pa ss",
        "https://pbx.example.test\\else",
        "https://pbx.example.test%2Fevil",
    ],
)
def test_invalid_origins(address):
    with pytest.raises(MiniPbxError, match="^invalid_url$"):
        normalize_origin(address)


def test_normalized_origins():
    assert (
        normalize_origin(" HTTPS://PBX.Example.Test.:443/ ")
        == "https://pbx.example.test"
    )
    assert (
        normalize_origin("https://pbx.example.test:8443")
        == "https://pbx.example.test:8443"
    )


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("active_calls", True),
        ("online", 1),
        ("waiting_calls", -1),
        ("telekom_total", "3"),
        ("extensions", {"11": "unknown"}),
        ("extensions", {"text": "offline"}),
    ],
)
def test_invalid_status(key, invalid):
    payload = make_status()
    payload[key] = invalid
    with pytest.raises(MiniPbxError, match="^invalid_response$"):
        MiniPbxStatus.parse(payload)


def test_missing_counter():
    payload = make_status()
    del payload["active_calls"]
    with pytest.raises(MiniPbxError, match="^invalid_response$"):
        MiniPbxStatus.parse(payload)


@pytest.mark.parametrize(
    "content", [b"", b"invalid", b"z" * 17000, b"-----BEGIN PRIVATE KEY-----"]
)
def test_invalid_ca(content):
    with pytest.raises(MiniPbxError, match="^invalid_ca$"):
        normalize_ca(content)
