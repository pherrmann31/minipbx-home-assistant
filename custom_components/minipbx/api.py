"""Use the local MiniPBX integration API over verified HTTPS."""

import json
import re
import ssl
import unicodedata
from dataclasses import dataclass, field
from typing import Self, TypedDict
from uuid import uuid4

import aiohttp
from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.serialization import Encoding
from yarl import URL

from .const import (
    CALLS_PATH,
    COUNT_FIELDS,
    DETAIL_COUNT_FIELDS,
    DETAILS_PATH,
    EXTENSION_STATES,
    STATUS_PATH,
)

MAX_CA_BYTES = 16_384
MAX_STATUS_BYTES = 256 * 1024
TIMEOUT = aiohttp.ClientTimeout(total=10)
PEM_CERTIFICATE = re.compile(
    rb"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----"
)
EXTENSION_NUMBER = re.compile(r"[0-9]{1,32}")
CALL_TARGET = re.compile(r"[1-9][0-9]{1,5}")
QUEUE_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
READ_ERRORS = {401: "invalid_auth", 503: "service_unavailable"}
CALL_ERRORS = {
    401: "call_invalid_auth",
    403: "call_rejected",
    404: "call_unsupported",
    409: "call_extension_unavailable",
    422: "call_invalid_target",
    429: "call_rate_limited",
    503: "call_service_unavailable",
}


class MiniPbxError(Exception):
    """Report a fixed error code without request or response data."""


class CallResult(TypedDict):
    """Fields returned to Home Assistant after Asterisk accepts a request."""

    request_id: str
    status: str
    duplicate: bool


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


def nullable_count(value: object) -> int | None:
    """Accept an unknown detail reading or a nonnegative integer."""
    if value is not None and (type(value) is not int or value < 0):
        raise MiniPbxError("invalid_response")
    return value


def named_records(
    payload: object, key: str, pattern: re.Pattern[str]
) -> dict[str, dict]:
    """Index a detail list by the stable identifiers supplied by MiniPBX."""
    if not isinstance(payload, list):
        raise MiniPbxError("invalid_response")
    records = {}
    for record in payload:
        if not isinstance(record, dict):
            raise MiniPbxError("invalid_response")
        identifier = record.get(key)
        name = record.get("name")
        if (
            not isinstance(identifier, str)
            or not pattern.fullmatch(identifier)
            or identifier in records
            or not isinstance(name, str)
            or not 1 <= len(name) <= 80
        ):
            raise MiniPbxError("invalid_response")
        records[identifier] = record
    return records


@dataclass(frozen=True, slots=True)
class ExtensionDetails:
    """Display name and current SIP channel count for one extension."""

    name: str
    active_channels: int | None


@dataclass(frozen=True, slots=True)
class QueueDetails:
    """Display name and waiting count for one queue."""

    name: str
    waiting_calls: int | None


@dataclass(frozen=True, slots=True)
class MiniPbxStatus:
    """Validated snapshot of the fields consumed by the integration."""

    online: bool
    counts: dict[str, int | None]
    extensions: dict[str, str]
    extension_details: dict[str, ExtensionDetails] = field(default_factory=dict)
    queues: dict[str, QueueDetails] = field(default_factory=dict)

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

    @classmethod
    def parse_details(cls, payload: object) -> Self:
        """Parse the detail endpoint and use its summary for existing entities."""
        if not isinstance(payload, dict):
            raise MiniPbxError("invalid_response")
        summary = cls.parse(payload.get("summary"))
        detail_counts = {
            key: nullable_count(payload.get(key)) for key in DETAIL_COUNT_FIELDS
        }
        extensions = {}
        for number, item in named_records(
            payload.get("extensions"), "number", EXTENSION_NUMBER
        ).items():
            if (
                number not in summary.extensions
                or item.get("registration") != summary.extensions[number]
            ):
                raise MiniPbxError("invalid_response")
            extensions[number] = ExtensionDetails(
                item["name"], nullable_count(item.get("active_channels"))
            )
        queues = {
            identifier: QueueDetails(
                item["name"], nullable_count(item.get("waiting_calls"))
            )
            for identifier, item in named_records(
                payload.get("queues"), "id", QUEUE_ID
            ).items()
        }
        return cls(
            summary.online,
            summary.counts | detail_counts,
            summary.extensions,
            extensions,
            queues,
        )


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
        self._origin = normalize_origin(origin)
        self._token = token
        self._tls = tls
        self._has_details = True

    async def async_get_status(self) -> MiniPbxStatus:
        """Use details when available and remember an explicit 404 for this client."""
        if self._has_details:
            try:
                payload = await self._async_request(
                    "GET",
                    DETAILS_PATH,
                    self._token,
                    200,
                    READ_ERRORS | {404: "details_unsupported"},
                )
            except MiniPbxError as err:
                if str(err) != "details_unsupported":
                    raise
                self._has_details = False
            else:
                return MiniPbxStatus.parse_details(payload)
        payload = await self._async_request(
            "GET", STATUS_PATH, self._token, 200, READ_ERRORS
        )
        return MiniPbxStatus.parse(payload)

    async def async_start_call(self, token: str, target: str) -> CallResult:
        """Send one call request. An ambiguous response is never retried."""
        if not CALL_TARGET.fullmatch(target):
            raise MiniPbxError("call_invalid_target")
        request_id = uuid4().hex
        payload = await self._async_request(
            "POST",
            CALLS_PATH,
            token,
            202,
            CALL_ERRORS,
            call_data={"target": target, "request_id": request_id},
        )
        if (
            not isinstance(payload, dict)
            or payload.get("request_id") != request_id
            or payload.get("status") != "submitted"
            or type(payload.get("duplicate")) is not bool
        ):
            raise MiniPbxError("call_uncertain")
        return {
            "request_id": request_id,
            "status": "submitted",
            "duplicate": payload["duplicate"],
        }

    async def _async_request(
        self,
        method: str,
        path: str,
        token: str,
        expected_status: int,
        errors: dict[int, str],
        *,
        call_data: dict[str, str] | None = None,
    ) -> object:
        """Apply one TLS and redaction policy to both endpoints."""
        headers = {"Authorization": f"Bearer {token}"}
        if call_data is not None:
            headers["X-MiniPBX"] = "1"
        invalid_response = (
            "call_uncertain" if call_data is not None else "invalid_response"
        )
        try:
            async with self._session.request(
                method,
                self._origin + path,
                headers=headers,
                json=call_data,
                ssl=self._tls,
                timeout=TIMEOUT,
                allow_redirects=False,
                raise_for_status=False,
            ) as response:
                if response.status != expected_status:
                    default = (
                        "call_uncertain"
                        if call_data is not None
                        else "unexpected_status"
                    )
                    raise MiniPbxError(errors.get(response.status, default))
                body = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    body.extend(chunk)
                    if len(body) > MAX_STATUS_BYTES:
                        raise MiniPbxError(invalid_response)
                return json.loads(body)
        except aiohttp.ClientSSLError, ssl.SSLError:
            raise MiniPbxError("tls_error") from None
        except aiohttp.ClientError, TimeoutError, OSError:
            raise MiniPbxError(
                "call_uncertain" if call_data is not None else "cannot_connect"
            ) from None
        except ValueError, RecursionError:
            raise MiniPbxError(invalid_response) from None
