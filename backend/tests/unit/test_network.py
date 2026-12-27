from ipaddress import ip_address, ip_network

import pytest
from starlette.requests import HTTPConnection

from rigor.api.network import arrived_over_https, client_address
from rigor.api.rate_limit import MAX_TRACKED_ADDRESSES, RateLimiter
from rigor.domain.errors import TooManyAttemptsError

PROXY = "192.0.2.2"
CLIENT = "203.0.113.7"
TRUSTED = (ip_network("192.0.2.0/24"),)


def connection(socket: str | None, scheme: str = "http", **headers: str) -> HTTPConnection:
    return HTTPConnection(
        {
            "type": "http",
            "scheme": scheme,
            "server": ("testserver", 80),
            "path": "/",
            "client": (socket, 50_000) if socket else None,
            "headers": [
                (name.replace("_", "-").encode(), value.encode()) for name, value in headers.items()
            ],
        }
    )


def test_the_trusted_proxy_tells_the_real_address() -> None:
    request = connection(PROXY, cf_connecting_ip=CLIENT)

    assert client_address(request, TRUSTED) == ip_address(CLIENT)


@pytest.mark.parametrize("socket", ["198.51.100.4", "203.0.113.2", "127.0.0.1"])
def test_nobody_else_can_claim_an_address(socket: str) -> None:
    request = connection(socket, cf_connecting_ip=CLIENT, x_forwarded_for=CLIENT)

    assert client_address(request, TRUSTED) == ip_address(socket)


def test_without_trusted_proxies_the_header_is_ignored() -> None:
    assert client_address(connection(PROXY, cf_connecting_ip=CLIENT), ()) == ip_address(PROXY)


@pytest.mark.parametrize("header", ["", "no-es-una-ip", f"{CLIENT}, {PROXY}"])
def test_an_invalid_header_falls_back_to_the_socket(header: str) -> None:
    request = connection(PROXY, cf_connecting_ip=header)

    assert client_address(request, TRUSTED) == ip_address(PROXY)


def test_mapped_addresses_count_as_ipv4() -> None:
    request = connection(f"::ffff:{PROXY}", cf_connecting_ip=CLIENT)

    assert client_address(request, TRUSTED) == ip_address(CLIENT)


def test_a_connection_without_address() -> None:
    assert client_address(connection(None), TRUSTED) is None


def test_https_is_only_believed_from_the_trusted_proxy() -> None:
    assert arrived_over_https(connection(CLIENT, scheme="https"), ())
    assert arrived_over_https(connection(PROXY, x_forwarded_proto="https"), TRUSTED)
    assert not arrived_over_https(connection(PROXY, x_forwarded_proto="http"), TRUSTED)
    assert not arrived_over_https(connection(CLIENT, x_forwarded_proto="https"), TRUSTED)


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limits_each_address_separately() -> None:
    clock = Clock()
    limiter = RateLimiter(2, clock)
    for _ in range(2):
        limiter.count(ip_address(CLIENT))
    clock.now += 20

    with pytest.raises(TooManyAttemptsError) as error:
        limiter.count(ip_address(CLIENT))
    limiter.count(ip_address("203.0.113.8"))

    assert error.value.retry_after_seconds == 40


def test_the_window_slides() -> None:
    clock = Clock()
    limiter = RateLimiter(1, clock)
    limiter.count(ip_address(CLIENT))
    clock.now += 60

    limiter.count(ip_address(CLIENT))


def test_an_ipv6_network_counts_as_one_client() -> None:
    limiter = RateLimiter(1)
    limiter.count(ip_address("2001:db8:1:2::1"))

    with pytest.raises(TooManyAttemptsError):
        limiter.count(ip_address("2001:db8:1:2:ffff::9"))
    limiter.count(ip_address("2001:db8:1:3::1"))


def test_inactive_addresses_do_not_accumulate() -> None:
    clock = Clock()
    limiter = RateLimiter(1, clock)
    for number in range(MAX_TRACKED_ADDRESSES):
        limiter.count(ip_address(number))
    clock.now += 60

    limiter.count(ip_address(CLIENT))

    assert len(limiter._requests) == 1
