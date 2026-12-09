import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .fetch import FetchResult

MAX_AGE = timedelta(days=7)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CachedFeed:
    text: str
    fetched_at: datetime


def load_feeds(path: Path) -> dict[str, CachedFeed]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        feeds = {}
        for url, entry in data["feeds"].items():
            fetched_at = datetime.fromisoformat(entry["fetched_at"])
            if fetched_at.tzinfo is None or not isinstance(entry["text"], str):
                raise ValueError(f"invalid entry for {url}")
            feeds[url] = CachedFeed(entry["text"], fetched_at)
        return feeds
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        log.warning("ignoring previous feeds %s: %s", path, e)
        return {}


def save_feeds(path: Path, feeds: Mapping[str, CachedFeed]) -> None:
    data = {
        "feeds": {
            url: {"fetched_at": feed.fetched_at.isoformat(), "text": feed.text}
            for url, feed in sorted(feeds.items())
        }
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def with_previous(
    results: Mapping[str, FetchResult], previous: Mapping[str, CachedFeed], now: datetime
) -> tuple[dict[str, FetchResult], dict[str, CachedFeed], dict[str, datetime]]:
    used: dict[str, FetchResult] = {}
    cache: dict[str, CachedFeed] = {}
    stale: dict[str, datetime] = {}
    for url, result in results.items():
        old = previous.get(url)
        if result.text is not None:
            used[url] = result
            cache[url] = CachedFeed(result.text, now)
        elif old is not None and now - old.fetched_at <= MAX_AGE:
            used[url] = FetchResult(url, text=old.text)
            cache[url] = old
            stale[url] = old.fetched_at
        else:
            used[url] = result
    return used, cache, stale
