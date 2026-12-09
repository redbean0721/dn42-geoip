import csv
import re
from collections import Counter
from collections.abc import Container, Iterable, Mapping
from dataclasses import dataclass
from ipaddress import IPv4Network, IPv6Network, ip_network

from .db import Inetnum

Network = IPv4Network | IPv6Network

REGISTRY_MNT = "DN42-MNT"

_URL = re.compile(r"https?://\S+")
_COUNTRY = re.compile(r"[A-Z]{2}")
_REGION = re.compile(r"[A-Z]{2}-[A-Z0-9]{1,3}")


@dataclass(frozen=True)
class GeofeedRow:
    prefix: Network
    country: str
    region: str = ""
    city: str = ""
    postal_code: str = ""


@dataclass(frozen=True)
class ParseError:
    line: int
    text: str
    reason: str


def geofeed_url(inetnum: Inetnum) -> str | None:
    if inetnum.geofeed:
        return inetnum.geofeed[0].strip()
    for remark in inetnum.remarks:
        if remark.strip().lower().startswith("geofeed"):
            match = _URL.search(remark)
            if match:
                return match.group(0)
    return None


def parse_geofeed(text: str) -> tuple[list[GeofeedRow], list[ParseError]]:
    parsed: list[tuple[int, str, GeofeedRow]] = []
    errors: list[ParseError] = []
    for number, line in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        content = line.split("#", 1)[0].strip()
        if not content:
            continue
        fields = [f.strip() for f in next(csv.reader([content]))]
        fields += [""] * (5 - len(fields))
        prefix_text, country, region, city, postal_code = fields[:5]
        try:
            prefix = ip_network(prefix_text)
        except ValueError:
            errors.append(ParseError(number, line, "invalid prefix"))
            continue
        country = country.upper()
        if country and not _COUNTRY.fullmatch(country):
            errors.append(ParseError(number, line, "invalid country"))
            continue
        region = region.upper()
        if region and not _REGION.fullmatch(region):
            errors.append(ParseError(number, line, "invalid region"))
            continue
        parsed.append((number, line, GeofeedRow(prefix, country, region, city, postal_code)))

    counts = Counter(row.prefix for _, _, row in parsed)
    rows = []
    for number, line, row in parsed:
        if counts[row.prefix] > 1:
            errors.append(ParseError(number, line, "duplicate prefix"))
        else:
            rows.append(row)
    errors.sort(key=lambda e: e.line)
    return rows, errors


def _within(inner: Network, outer: Network) -> bool:
    if isinstance(inner, IPv4Network) and isinstance(outer, IPv4Network):
        return inner.subnet_of(outer)
    if isinstance(inner, IPv6Network) and isinstance(outer, IPv6Network):
        return inner.subnet_of(outer)
    return False


def filter_rows(
    owner: Network, rows: Iterable[GeofeedRow], geofeed_prefixes: Iterable[Network]
) -> list[GeofeedRow]:
    more_specific = [p for p in geofeed_prefixes if p != owner and _within(p, owner)]
    return [
        row
        for row in rows
        if _within(row.prefix, owner) and not any(_within(row.prefix, p) for p in more_specific)
    ]


def most_specific[T](prefix: Network, table: Mapping[Network, T]) -> T | None:
    for length in range(prefix.prefixlen, -1, -1):
        found = table.get(prefix.supernet(new_prefix=length))
        if found is not None:
            return found
    return None


def _country(inetnum: Inetnum) -> str | None:
    if len(inetnum.country) != 1:
        return None
    country = inetnum.country[0].strip().upper()
    return country if _COUNTRY.fullmatch(country) else None


def _located(inetnum: Inetnum, fetched: Container[str]) -> bool:
    return geofeed_url(inetnum) in fetched or _country(inetnum) is not None


def country_rows(inetnums: Iterable[Inetnum], fetched: Container[str]) -> list[GeofeedRow]:
    rows = []
    for inetnum in inetnums:
        if geofeed_url(inetnum) in fetched:
            continue
        country = _country(inetnum)
        if country is not None:
            rows.append(GeofeedRow(inetnum.prefix, country))
    return rows


def blank_rows(inetnums: Iterable[Inetnum], fetched: Container[str]) -> list[GeofeedRow]:
    inetnums = list(inetnums)
    located = {n.prefix: n for n in inetnums if _located(n, fetched)}
    rows = []
    for inetnum in inetnums:
        if inetnum.prefix in located or REGISTRY_MNT in inetnum.mnt_by:
            continue
        if inetnum.prefix.prefixlen > 0:
            parent = most_specific(inetnum.prefix.supernet(), located)
            if parent is not None:
                continue
        rows.append(GeofeedRow(inetnum.prefix, ""))
    return rows


def merge(
    geofeed: Iterable[GeofeedRow],
    country: Iterable[GeofeedRow],
    blank: Iterable[GeofeedRow] = (),
) -> list[GeofeedRow]:
    merged: dict[Network, GeofeedRow] = {}
    for row in geofeed:
        merged.setdefault(row.prefix, row)
    for row in country:
        merged[row.prefix] = row
    for row in blank:
        merged.setdefault(row.prefix, row)
    return sorted(merged.values(), key=lambda r: (r.prefix.version, r.prefix))
