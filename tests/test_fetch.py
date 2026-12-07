import asyncio
import hashlib
import ssl
from collections.abc import Callable

import httpx2
import pytest

from dn42_geoip import fetch
from dn42_geoip.fetch import DN42_CA, Clients, FetchResult, fetch_all, is_dn42_host

DN42_CA_SHA256 = "7c162cdab7cb97e98c60c004eb36d74e7bec0d7feb20ab59bc9e99658b62d3e7"

Handler = Callable[[httpx2.Request], httpx2.Response]


def test_dn42_ca_fingerprint() -> None:
    der = ssl.PEM_cert_to_DER_cert(DN42_CA.read_text())
    assert hashlib.sha256(der).hexdigest() == DN42_CA_SHA256


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("burble.dn42", True),
        ("GEOFEED.LTY.DN42.", True),
        ("172.20.1.1", True),
        ("fd42:4242::1", True),
        ("dn42.eu", False),
        ("example.com", False),
        ("10.0.0.1", False),
    ],
)
def test_is_dn42_host(host: str, expected: bool) -> None:
    assert is_dn42_host(host) is expected


def run(urls: list[str], dn42: Handler, public: Handler) -> dict[str, FetchResult]:
    async def go() -> dict[str, FetchResult]:
        async with (
            httpx2.AsyncClient(transport=httpx2.MockTransport(dn42)) as d,
            httpx2.AsyncClient(transport=httpx2.MockTransport(public)) as p,
        ):
            return await fetch_all(urls, Clients(d, p))

    return asyncio.run(go())


def unexpected(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError(f"wrong client for {request.url}")


def test_routes_by_host() -> None:
    results = run(
        ["https://a.dn42/geofeed.csv", "https://a.example/geofeed.csv"],
        lambda r: httpx2.Response(200, text="dn42"),
        lambda r: httpx2.Response(200, text="public"),
    )
    assert results["https://a.dn42/geofeed.csv"].text == "dn42"
    assert results["https://a.example/geofeed.csv"].text == "public"


def test_redirect_switches_client() -> None:
    results = run(
        ["http://a.example/geofeed.csv"],
        lambda r: httpx2.Response(200, text=f"from {r.url}"),
        lambda r: httpx2.Response(301, headers={"location": "https://b.dn42/feed.csv"}),
    )
    assert results["http://a.example/geofeed.csv"].text == "from https://b.dn42/feed.csv"


def test_too_many_redirects() -> None:
    results = run(
        ["https://a.dn42/loop"],
        lambda r: httpx2.Response(302, headers={"location": "/loop"}),
        unexpected,
    )
    assert results["https://a.dn42/loop"].error == "more than 3 redirects"


def test_errors() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        match request.url.path:
            case "/missing":
                return httpx2.Response(404)
            case "/big":
                return httpx2.Response(200, content=b"x" * (fetch.MAX_BYTES + 1))
            case "/latin1":
                return httpx2.Response(200, content="Zürich".encode("latin-1"))
            case "/slow":
                raise httpx2.ConnectTimeout("", request=request)
            case _:
                raise httpx2.ConnectError("refused", request=request)

    base = "https://a.dn42"
    results = run(
        [
            f"{base}/missing",
            f"{base}/big",
            f"{base}/latin1",
            f"{base}/down",
            f"{base}/slow",
            "ftp://a.dn42/x",
        ],
        handler,
        unexpected,
    )
    assert {url.removeprefix(base): r.error for url, r in results.items()} == {
        "/missing": "HTTP 404",
        "/big": f"larger than {fetch.MAX_BYTES} bytes",
        "/latin1": "not UTF-8",
        "/down": "ConnectError: refused",
        "/slow": "ConnectTimeout",
        "ftp://a.dn42/x": "unsupported scheme 'ftp'",
    }
