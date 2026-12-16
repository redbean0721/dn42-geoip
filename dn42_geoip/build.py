from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from .db import Inetnum
from .fetch import FetchResult
from .overrides import apply_overrides
from .resolve import (
    GeofeedRow,
    ParseError,
    blank_rows,
    country_rows,
    filter_rows,
    geofeed_url,
    merge,
    parse_geofeed,
)


@dataclass
class FeedReport:
    url: str
    error: str | None = None
    rows: int = 0
    used: int = 0
    parse_errors: list[ParseError] = field(default_factory=list)


@dataclass
class BuildResult:
    rows: list[GeofeedRow]
    feeds: list[FeedReport]


def build(
    inetnums: Iterable[Inetnum],
    results: Mapping[str, FetchResult],
    overrides: Iterable[GeofeedRow] = (),
) -> BuildResult:
    inetnums = list(inetnums)
    referenced = [(n, url) for n in inetnums if (url := geofeed_url(n)) is not None]
    geofeed_prefixes = [n.prefix for n, _ in referenced]

    feeds: dict[str, FeedReport] = {}
    parsed: dict[str, list[GeofeedRow]] = {}
    for url, result in results.items():
        report = feeds[url] = FeedReport(url, error=result.error)
        if result.text is not None:
            rows, errors = parse_geofeed(result.text)
            parsed[url] = rows
            report.rows = len(rows)
            report.parse_errors = errors

    geofeed: list[GeofeedRow] = []
    for inetnum, url in referenced:
        if url not in parsed:
            continue
        kept = filter_rows(inetnum.prefix, parsed[url], geofeed_prefixes)
        feeds[url].used += len(kept)
        geofeed.extend(kept)

    fetched = parsed.keys()
    rows = merge(geofeed, country_rows(inetnums, fetched), blank_rows(inetnums, fetched))
    rows = apply_overrides(rows, overrides)
    return BuildResult(rows, sorted(feeds.values(), key=lambda f: f.url))
