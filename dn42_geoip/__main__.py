import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from .build import build
from .cache import load_feeds, save_feeds, with_previous
from .config import Settings
from .db import connect, read_inetnums, read_meta, read_routes
from .fetch import fetch_all
from .nexttrace import nexttrace_rows
from .output import write_geofeed, write_nexttrace
from .overrides import OverridesError, load_overrides
from .resolve import geofeed_url

log = logging.getLogger("dn42_geoip")

MIN_FETCHED_RATIO = 0.5


def main() -> None:
    parser = argparse.ArgumentParser(prog="dn42_geoip")
    parser.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    parser.add_argument("-v", "--verbose", action="store_true", help="log every parse error")
    parser.add_argument(
        "--previous-feeds", type=Path, help="reuse geofeeds from here when a fetch fails"
    )
    parser.add_argument("--feeds-out", type=Path, help="save fetched geofeeds here")
    parser.add_argument("--nt-output", type=Path, help="also write NextTrace format here")
    parser.add_argument("--overrides", type=Path, help="manual rows that replace generated ones")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    overrides = []
    if args.overrides:
        try:
            overrides = load_overrides(args.overrides)
        except OverridesError as e:
            for error in e.errors:
                log.error("%s:%d %s: %s", args.overrides, error.line, error.reason, error.text)
            sys.exit(1)

    settings = Settings()
    with connect(settings.database_url.get_secret_value()) as conn:
        meta = read_meta(conn)
        inetnums = read_inetnums(conn)
        routes = read_routes(conn)
    log.info(
        "registry commit %s, synced %s, %d inetnums", meta.commit, meta.synced_at, len(inetnums)
    )

    urls = {url for n in inetnums if (url := geofeed_url(n)) is not None}
    results = asyncio.run(fetch_all(urls))
    previous = load_feeds(args.previous_feeds) if args.previous_feeds else {}
    used, cache, stale = with_previous(results, previous, datetime.now(UTC))
    result = build(inetnums, used, overrides)

    for feed in result.feeds:
        fetch_error = results[feed.url].error
        if feed.url in stale:
            log.warning("%s: %s, using copy from %s", feed.url, fetch_error, stale[feed.url])
        elif fetch_error:
            log.warning("%s: %s", feed.url, fetch_error)
            continue
        if feed.parse_errors or feed.used < feed.rows:
            log.warning(
                "%s: %d rows, %d used, %d invalid",
                feed.url,
                feed.rows,
                feed.used,
                len(feed.parse_errors),
            )
        for error in feed.parse_errors:
            log.debug("%s:%d %s: %s", feed.url, error.line, error.reason, error.text)

    fetched = sum(1 for r in results.values() if r.text is not None)
    log.info(
        "%d/%d geofeeds fetched, %d reused, %d overrides, %d entries",
        fetched,
        len(results),
        len(stale),
        len(overrides),
        len(result.rows),
    )
    if fetched < len(results) * MIN_FETCHED_RATIO:
        log.error(
            "fewer than %d%% of geofeeds fetched, not writing output", MIN_FETCHED_RATIO * 100
        )
        sys.exit(1)

    if args.output:
        with args.output.open("w", encoding="utf-8", newline="") as out:
            write_geofeed(out, result.rows, meta)
    else:
        write_geofeed(sys.stdout, result.rows, meta)
    if args.nt_output:
        with args.nt_output.open("w", encoding="utf-8", newline="") as out:
            write_nexttrace(out, nexttrace_rows(result.rows, inetnums, routes), meta)
    if args.feeds_out:
        save_feeds(args.feeds_out, cache)


if __name__ == "__main__":
    main()
