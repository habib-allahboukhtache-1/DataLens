"""Validation of user-supplied provider base URLs (SSRF hardening).

Rules:
- only ``http`` and ``https`` are accepted (no ``file://``, ``gopher://`` …);
- credentials embedded in the URL are rejected;
- link-local, multicast, reserved and unspecified addresses (including cloud
  metadata endpoints such as 169.254.169.254) are always rejected;
- loopback/private addresses are rejected unless ``allow_private`` is true,
  which is the default for this local-first application (Ollama listens on
  127.0.0.1) but can be disabled in deployments.

Limitation: this is a syntax/literal-IP check. A public hostname that resolves
to a private address is not detected here (DNS resolution at request time is
outside this validation), which is documented in docs/security.md.
"""

import ipaddress
from urllib.parse import urlparse

_BLOCKED_HOSTNAMES = {
    "metadata",
    "metadata.google.internal",
    "metadata.azure.internal",
    "instance-data",
}


class ProviderUrlError(ValueError):
    """A provider URL that must not be used."""


def _check_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address, allow_private: bool) -> None:
    if address.is_link_local or address.is_multicast or address.is_reserved:
        raise ProviderUrlError(
            f"The provider address {address} is not allowed (link-local/metadata/reserved)."
        )
    if address.is_unspecified:
        raise ProviderUrlError("The provider URL must name a real host.")
    if not allow_private and (address.is_private or address.is_loopback):
        raise ProviderUrlError(
            f"The provider address {address} is on a private or loopback network, which "
            "this deployment blocks. Configure a public endpoint or enable private "
            "provider URLs."
        )


def validate_provider_base_url(url: str | None, *, allow_private: bool = True) -> str | None:
    """Return the cleaned URL or raise ``ProviderUrlError`` with a clear reason."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ProviderUrlError("The provider URL must use http or https.")
    if not parsed.hostname:
        raise ProviderUrlError("The provider URL must include a host name.")
    if parsed.username or parsed.password:
        raise ProviderUrlError("The provider URL must not embed credentials.")
    try:
        parsed.port  # noqa: B018 - raises ValueError for an invalid port
    except ValueError as exc:
        raise ProviderUrlError("The provider URL has an invalid port.") from exc
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTNAMES:
        raise ProviderUrlError(f"The host '{host}' is a cloud metadata endpoint and is blocked.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not allow_private and (host == "localhost" or host.endswith(".localhost")):
            raise ProviderUrlError(
                "The provider URL points at localhost, which this deployment blocks."
            ) from None
    else:
        _check_ip(address, allow_private)
    return cleaned
