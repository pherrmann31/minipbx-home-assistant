"""Read the MiniPBX status API over verified HTTPS."""

import json
import re
import ssl
import unicodedata
from dataclasses import dataclass
from typing import Self

import aiohttp
from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.serialization import Encoding
from yarl import URL

from .const import COUNT_FIELDS, EXTENSION_STATES, STATUS_PATH

MAX_CA_BYTES = 16_384
MAX_STATUS_BYTES = 256 * 1024
TIMEOUT = aiohttp.ClientTimeout(total=10)
PEM_CERTIFICATE = re.compile(
    rb"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----"
)
EXTENSION_NUMBER = re.compile(r"[0-9]{1,32}")


class MiniPbxError(Exception):
    """Report a fixed error code without request or response data."""


def normalize_origin(value: str) -> str:
    """Accept an HTTPS authority with an optional port and trailing slash."""
    value = value.strip()
    if any(
        char.isspace() or unicodedata.category(char).startswith("C") for char in value
    ):
        raise MiniPbxError("invalid_url")
    if any(char in value for char in "@?#%\\"):
        raise MiniPbxError("invalid_url")
    try:
        # Keeping the path encoded prevents normalization from hiding path segments.
        url = URL(value, encoded=True)
        if (
            url.scheme != "https"
            or not url.host
            or url.raw_path not in ("", "/")
            or url.port is None
            or url.port < 1
        ):
            raise ValueError
        host = url.host.rstrip(".").lower()
        if not host:
            raise ValueError
        if ":" not in host:
            host = host.encode("idna").decode("ascii")
            if not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in host.split(".")
            ):
                raise ValueError
        return str(URL.build(scheme="https", host=host, port=url.port).origin())
    except ValueError, UnicodeError:
        raise MiniPbxError("invalid_url") from None


def normalize_ca(content: bytes) -> str:
    """Convert one public PEM or DER root certificate to canonical PEM."""
    if not content or len(content) > MAX_CA_BYTES:
        raise MiniPbxError("invalid_ca")
    try:
        if PEM_CERTIFICATE.fullmatch(content.strip()):
            certificate = x509.load_pem_x509_certificate(content.strip())
        else:
            certificate = x509.load_der_x509_certificate(content)
        if not certificate.extensions.get_extension_for_class(
            x509.BasicConstraints
        ).value.ca:
            raise ValueError
        certificate.verify_directly_issued_by(certificate)
        return certificate.public_bytes(Encoding.PEM).decode("ascii")
    except (
        ValueError,
        TypeError,
        x509.ExtensionNotFound,
        x509.DuplicateExtension,
        InvalidSignature,
        UnsupportedAlgorithm,
    ):
        raise MiniPbxError("invalid_ca") from None


def create_tls_context(ca_pem: str | None) -> ssl.SSLContext:
    """Use the supplied root for this client, or the platform default roots."""
    if ca_pem is None:
        context = ssl.create_default_context()
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        try:
            context.load_verify_locations(cadata=ca_pem)
        except ssl.SSLError, ValueError:
            raise MiniPbxError("invalid_ca") from None
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.hostname_checks_common_name = False
    return context


@dataclass(frozen=True, slots=True)
class MiniPbxStatus:
    """Validated snapshot of the fields consumed by the integration."""

    online: bool
    counts: dict[str, int]
    extensions: dict[str, str]

    @classmethod
    def parse(cls, payload: object) -> Self:
        """Reject missing or invalid readings without substituting zeros."""
        if not isinstance(payload, dict) or type(payload.get("online")) is not bool:
            raise MiniPbxError("invalid_response")
        counts = {}
        for key in COUNT_FIELDS:
            value = payload.get(key)
            if type(value) is not int or value < 0:
                raise MiniPbxError("invalid_response")
            counts[key] = value
        extensions = payload.get("extensions")
        if not isinstance(extensions, dict) or any(
            not EXTENSION_NUMBER.fullmatch(number) or state not in EXTENSION_STATES
            for number, state in extensions.items()
        ):
            raise MiniPbxError("invalid_response")
        return cls(payload["online"], counts, extensions)


class MiniPbxClient:
    """Use one TLS context for every request made by this client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        origin: str,
        token: str,
        tls: ssl.SSLContext,
    ) -> None:
        self._session = session
        self._url = normalize_origin(origin) + STATUS_PATH
        self._token = token
        self._tls = tls

    async def async_get_status(self) -> MiniPbxStatus:
        """Fetch the snapshot without following redirects or exposing errors."""
        try:
            async with self._session.get(
                self._url,
                headers={"Authorization": f"Bearer {self._token}"},
                ssl=self._tls,
                timeout=TIMEOUT,
                allow_redirects=False,
                raise_for_status=False,
            ) as response:
                if response.status == 401:
                    raise MiniPbxError("invalid_auth")
                if response.status == 503:
                    raise MiniPbxError("service_unavailable")
                if response.status != 200:
                    raise MiniPbxError("unexpected_status")
                body = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    body.extend(chunk)
                    if len(body) > MAX_STATUS_BYTES:
                        raise MiniPbxError("invalid_response")
                return MiniPbxStatus.parse(json.loads(body))
        except aiohttp.ClientSSLError, ssl.SSLError:
            raise MiniPbxError("tls_error") from None
        except aiohttp.ClientError, TimeoutError, OSError:
            raise MiniPbxError("cannot_connect") from None
        except ValueError, RecursionError:
            raise MiniPbxError("invalid_response") from None
