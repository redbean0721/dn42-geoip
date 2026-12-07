import asyncio
import ssl
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from ipaddress import ip_address, ip_network
from pathlib import Path

import httpx2

DN42_CA = Path(__file__).with_name("dn42-root-ca.crt")
DN42_NETWORKS = (ip_network("172.20.0.0/14"), ip_network("fd00::/8"))

MAX_BYTES = 1 << 20
MAX_REDIRECTS = 3
CONCURRENCY = 8
DEADLINE = 30.0
TIMEOUT = httpx2.Timeout(DEADLINE, connect=10.0)
HEADERS = {"User-Agent": "dn42-geoip"}


class FetchError(Exception):
    pass


@dataclass(frozen=True)
class FetchResult:
    url: str
    text: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class Clients:
    dn42: httpx2.AsyncClient
    public: httpx2.AsyncClient


def is_dn42_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    if host.endswith(".dn42"):
        return True
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in DN42_NETWORKS)


@asynccontextmanager
async def make_clients() -> AsyncIterator[Clients]:
    dn42_context = ssl.create_default_context(cafile=DN42_CA)
    async with (
        httpx2.AsyncClient(
            verify=dn42_context, timeout=TIMEOUT, headers=HEADERS, trust_env=False
        ) as dn42,
        httpx2.AsyncClient(timeout=TIMEOUT, headers=HEADERS, trust_env=False) as public,
    ):
        yield Clients(dn42, public)


async def _get(clients: Clients, url: str) -> str:
    current = httpx2.URL(url)
    for _ in range(MAX_REDIRECTS + 1):
        if current.scheme not in ("http", "https"):
            raise FetchError(f"unsupported scheme {current.scheme!r}")
        client = clients.dn42 if is_dn42_host(current.host) else clients.public
        async with client.stream("GET", current) as response:
            if response.is_redirect:
                current = current.join(response.headers["location"])
                continue
            if response.status_code != 200:
                raise FetchError(f"HTTP {response.status_code}")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise FetchError(f"larger than {MAX_BYTES} bytes")
        try:
            return body.decode("utf-8")
        except UnicodeDecodeError as e:
            raise FetchError("not UTF-8") from e
    raise FetchError(f"more than {MAX_REDIRECTS} redirects")


async def _fetch(clients: Clients, semaphore: asyncio.Semaphore, url: str) -> FetchResult:
    async with semaphore:
        try:
            async with asyncio.timeout(DEADLINE):
                return FetchResult(url, text=await _get(clients, url))
        except FetchError as e:
            return FetchResult(url, error=str(e))
        except TimeoutError:
            return FetchResult(url, error=f"timed out after {DEADLINE}s")
        except httpx2.HTTPError as e:
            name = type(e).__name__
            return FetchResult(url, error=f"{name}: {e}" if str(e) else name)


async def fetch_all(urls: Iterable[str], clients: Clients | None = None) -> dict[str, FetchResult]:
    unique = sorted(set(urls))
    semaphore = asyncio.Semaphore(CONCURRENCY)
    if clients is None:
        async with make_clients() as made:
            results = await asyncio.gather(*(_fetch(made, semaphore, u) for u in unique))
    else:
        results = await asyncio.gather(*(_fetch(clients, semaphore, u) for u in unique))
    return {r.url: r for r in results}
