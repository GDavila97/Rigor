"""De dónde viene una petición. Las cabeceras de un proxy solo valen si el proxy es de confianza."""

from collections.abc import Sequence
from ipaddress import IPv4Address, IPv6Address, ip_address

from starlette.requests import HTTPConnection

from rigor.config import IPNetwork

type IPAddress = IPv4Address | IPv6Address


def client_address(connection: HTTPConnection, trusted: Sequence[IPNetwork]) -> IPAddress | None:
    socket = _socket_address(connection)
    if _is_trusted(socket, trusted):
        return _parse(connection.headers.get("cf-connecting-ip")) or socket
    return socket


def arrived_over_https(connection: HTTPConnection, trusted: Sequence[IPNetwork]) -> bool:
    if connection.url.scheme == "https":
        return True
    forwarded = connection.headers.get("x-forwarded-proto")
    return forwarded == "https" and _is_trusted(_socket_address(connection), trusted)


def _socket_address(connection: HTTPConnection) -> IPAddress | None:
    return _parse(connection.client.host) if connection.client else None


def _is_trusted(address: IPAddress | None, trusted: Sequence[IPNetwork]) -> bool:
    return address is not None and any(address in network for network in trusted)


def _parse(value: str | None) -> IPAddress | None:
    try:
        address = ip_address(value or "")
    except ValueError:
        return None
    # Un socket de doble pila presenta las IPv4 como `::ffff:a.b.c.d`.
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address
