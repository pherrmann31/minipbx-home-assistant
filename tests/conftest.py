"""Test data and ephemeral loopback HTTPS servers."""

import asyncio
import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

import pytest
from aiohttp import ClientSession, web
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from custom_components.minipbx.api import (
    MiniPbxClient,
    create_tls_context,
    normalize_ca,
)
from custom_components.minipbx.const import CALLS_PATH, DETAILS_PATH, STATUS_PATH

TOKEN = "fixture-key-pbx-a"
OTHER_TOKEN = "fixture-key-pbx-b"
CALL_TOKEN = "fixture-call-key-pbx-a"
OTHER_CALL_TOKEN = "fixture-call-key-pbx-b"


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


def make_status() -> dict:
    """Return a fresh example response with a true zero and all SIP states."""
    return {
        "online": True,
        "active_calls": 1,
        "waiting_calls": 0,
        "extensions_registered": 2,
        "extensions_total": 3,
        "extensions": {"11": "available", "21": "registered", "31": "offline"},
        "telekom_registered": 2,
        "telekom_total": 3,
    }


def make_details(summary: dict) -> dict:
    """Create the version 0.1.2 response shape."""
    return {
        "summary": summary,
        "active_channels": 3,
        "calls_processed_since_start": 240,
        "extensions": [
            {
                "number": number,
                "name": f"Phone {number}",
                "registration": registration,
                "active_channels": 2 if number == "11" else 0,
            }
            for number, registration in summary["extensions"].items()
        ],
        "queues": [
            {"id": "support", "name": "Support", "waiting_calls": 0},
            {"id": "sales", "name": "Sales", "waiting_calls": None},
        ],
    }


@dataclass
class PbxServer:
    """Track requests that make it past the HTTPS handshake."""

    url: str
    ca_pem: bytes
    ca_der: bytes
    token: str
    payload: dict = field(default_factory=make_status)
    status: int = 200
    requested_auth: list[str | None] = field(default_factory=list)
    location: str | None = None
    details_status: int = 404
    details_payload: dict | None = None
    detail_requests: list[str | None] = field(default_factory=list)
    call_token: str | None = None
    call_status: int = 202
    call_outcome: str = "submitted"
    call_duplicate: bool = False
    call_requests: list[tuple[str | None, str | None, str, dict]] = field(
        default_factory=list
    )
    call_wait: asyncio.Event | None = None

    async def handle(self, request: web.Request) -> web.Response:
        self.requested_auth.append(request.headers.get("Authorization"))
        if self.location:
            return web.Response(status=302, headers={"Location": self.location})
        if self.status != 200:
            return web.Response(status=self.status, text=self.token)
        if self.requested_auth[-1] != f"Bearer {self.token}":
            return web.Response(status=401)
        return web.json_response(self.payload)

    async def handle_details(self, request: web.Request) -> web.Response:
        auth = request.headers.get("Authorization")
        self.detail_requests.append(auth)
        if self.details_status != 200:
            return web.Response(status=self.details_status, text=self.token)
        if auth != f"Bearer {self.token}":
            return web.Response(status=401)
        return web.json_response(
            self.details_payload
            if self.details_payload is not None
            else make_details(self.payload)
        )

    async def handle_call(self, request: web.Request) -> web.Response:
        auth = request.headers.get("Authorization")
        payload = await request.json()
        self.call_requests.append(
            (auth, request.headers.get("X-MiniPBX"), request.content_type, payload)
        )
        if self.call_wait is not None:
            await self.call_wait.wait()
        if self.call_token is None or auth != f"Bearer {self.call_token}":
            return web.Response(status=401)
        if self.call_status != 202:
            return web.Response(status=self.call_status, text=self.call_token)
        return web.json_response(
            {
                "request_id": payload["request_id"],
                "status": self.call_outcome,
                "duplicate": self.call_duplicate,
            },
            status=202,
        )


def make_tls(
    directory: Path, *, expired: bool = False
) -> tuple[ssl.SSLContext, x509.Certificate]:
    """Create an independent CA and a server certificate for loopback only."""
    now = datetime.now(UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fixture Root")])
    root = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=4))
        .not_valid_after(now + timedelta(days=4))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
        .issuer_name(ca_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=2))
        .not_valid_after(now + timedelta(days=-1 if expired else 1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    cert_path = directory / "server.pem"
    key_path = directory / "server.key"
    cert_path.write_bytes(cert.public_bytes(Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    return context, root


@pytest.fixture
async def pbx_factory(socket_enabled, tmp_path, aiohttp_server):
    """Start an HTTPS endpoint with a fresh CA and ephemeral port per call."""
    number = 0

    async def start(token=TOKEN, *, expired=False):
        nonlocal number
        number += 1
        directory = tmp_path / str(number)
        directory.mkdir()
        tls, root = make_tls(directory, expired=expired)
        pbx = PbxServer(
            "", root.public_bytes(Encoding.PEM), root.public_bytes(Encoding.DER), token
        )
        app = web.Application()
        app.router.add_get(STATUS_PATH, pbx.handle)
        app.router.add_get(DETAILS_PATH, pbx.handle_details)
        app.router.add_post(CALLS_PATH, pbx.handle_call)
        server = await aiohttp_server(app, host="127.0.0.1", ssl=tls)
        pbx.url = f"https://127.0.0.1:{server.port}"
        return pbx

    return start
