from ipaddress import ip_network

from dn42_geoip.build import build
from dn42_geoip.db import Inetnum
from dn42_geoip.fetch import FetchResult
from dn42_geoip.resolve import GeofeedRow

FEED = "https://a.dn42/geofeed.csv"
DOWN = "https://down.dn42/geofeed.csv"


def test_build() -> None:
    inetnums = [
        Inetnum(ip_network("172.20.0.0/26"), "A", ["TW"], [FEED], []),
        Inetnum(ip_network("fd00::/48"), "A6", ["TW"], [FEED], []),
        Inetnum(ip_network("172.20.0.32/27"), "B", ["US"], [], []),
        Inetnum(ip_network("172.20.1.0/27"), "C", ["JP"], [DOWN], []),
    ]
    text = (
        "172.20.0.0/27,TW,TW-TPE,Taipei,100\n"
        "172.20.0.32/27,TW,,,\n"
        "fd00::/48,TW,,,\n"
        "172.21.0.0/24,TW,,,\n"
        "bad\n"
    )
    result = build(
        inetnums, {FEED: FetchResult(FEED, text=text), DOWN: FetchResult(DOWN, error="HTTP 404")}
    )
    assert result.rows == [
        GeofeedRow(ip_network("172.20.0.0/27"), "TW", "TW-TPE", "Taipei", "100"),
        GeofeedRow(ip_network("172.20.0.32/27"), "US"),
        GeofeedRow(ip_network("172.20.1.0/27"), "JP"),
        GeofeedRow(ip_network("fd00::/48"), "TW"),
    ]
    feed, down = result.feeds
    assert (down.url, down.error) == (DOWN, "HTTP 404")
    assert (feed.rows, feed.used, len(feed.parse_errors)) == (4, 3, 1)
