import argparse
import asyncio
import logging
import sys
from pathlib import Path

from .build import build
from .config import Settings
from .db import connect, read_inetnums, read_meta
from .fetch import fetch_all
from .output import write_geofeed
from .resolve import geofeed_url

log = logging.getLogger("dn42_geoip")

MIN_FETCHED_RATIO = 0.5


def main() -> None:
    parser = argparse.ArgumentParser(prog="dn42_geoip")
    parser.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    parser.add_argument("-v", "--verbose", action="store_true", help="log every parse error")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    settings = Settings()
    with connect(settings.database_url.get_secret_value()) as conn:
        meta = read_meta(conn)
        inetnums = read_inetnums(conn)
    log.info(
        "registry commit %s, synced %s, %d inetnums", meta.commit, meta.synced_at, len(inetnums)
    )

    urls = {url for n in inetnums if (url := geofeed_url(n)) is not None}
    results = asyncio.run(fetch_all(urls))
    result = build(inetnums, results)

    for feed in result.feeds:
        if feed.error:
            log.warning("%s: %s", feed.url, feed.error)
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

    fetched = sum(1 for f in result.feeds if not f.error)
    log.info("%d/%d geofeeds fetched, %d entries", fetched, len(result.feeds), len(result.rows))
    if fetched < len(result.feeds) * MIN_FETCHED_RATIO:
        log.error(
            "fewer than %d%% of geofeeds fetched, not writing output", MIN_FETCHED_RATIO * 100
        )
        sys.exit(1)

    if args.output:
        with args.output.open("w", encoding="utf-8", newline="") as out:
            write_geofeed(out, result.rows, meta)
    else:
        write_geofeed(sys.stdout, result.rows, meta)


if __name__ == "__main__":
    main()
