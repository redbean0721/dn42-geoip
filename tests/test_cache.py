from datetime import UTC, datetime, timedelta
from pathlib import Path

from dn42_geoip.cache import CachedFeed, load_feeds, save_feeds, with_previous
from dn42_geoip.fetch import FetchResult

NOW = datetime(2026, 12, 8, tzinfo=UTC)


def test_with_previous() -> None:
    results = {
        "ok": FetchResult("ok", text="new"),
        "recent": FetchResult("recent", error="HTTP 500"),
        "old": FetchResult("old", error="HTTP 500"),
        "never": FetchResult("never", error="HTTP 500"),
    }
    previous = {
        "ok": CachedFeed("older", NOW - timedelta(days=1)),
        "recent": CachedFeed("kept", NOW - timedelta(days=7)),
        "old": CachedFeed("expired", NOW - timedelta(days=7, seconds=1)),
        "gone": CachedFeed("unreferenced", NOW - timedelta(days=1)),
    }
    used, cache, stale = with_previous(results, previous, NOW)
    assert {u: r.text for u, r in used.items()} == {
        "ok": "new",
        "recent": "kept",
        "old": None,
        "never": None,
    }
    assert used["old"].error == "HTTP 500"
    assert cache == {"ok": CachedFeed("new", NOW), "recent": previous["recent"]}
    assert stale == {"recent": NOW - timedelta(days=7)}


def test_save_and_load(tmp_path: Path) -> None:
    path = tmp_path / "feeds.json"
    feeds = {"https://a.dn42/geofeed.csv": CachedFeed("172.20.0.0/24,TW,,,\n", NOW)}
    save_feeds(path, feeds)
    assert load_feeds(path) == feeds


def test_load_missing_or_invalid(tmp_path: Path) -> None:
    assert load_feeds(tmp_path / "missing.json") == {}
    bad = tmp_path / "bad.json"
    for content in [
        "not json",
        "{}",
        '{"feeds": {"u": {"text": "x", "fetched_at": "2026-12-08"}}}',
    ]:
        bad.write_text(content)
        assert load_feeds(bad) == {}
