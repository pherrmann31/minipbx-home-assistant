"""Test data and ephemeral loopback HTTPS servers."""

import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

import pytest
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from custom_components.minipbx.const import STATUS_PATH

TOKEN = "fixture-key-pbx-a"
OTHER_TOKEN = "fixture-key-pbx-b"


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

    async def handle(self, request: web.Request) -> web.Response:
        self.requested_auth.append(request.headers.get("Authorization"))
        if self.location:
            return web.Response(status=302, headers={"Location": self.location})
        if self.status != 200:
            return web.Response(status=self.status, text=self.token)
        if self.requested_auth[-1] != f"Bearer {self.token}":
            return web.Response(status=401)
        return web.json_response(self.payload)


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
        server = await aiohttp_server(app, host="127.0.0.1", ssl=tls)
        pbx.url = f"https://127.0.0.1:{server.port}"
        return pbx

    return start
