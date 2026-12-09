from ipaddress import ip_network

from dn42_geoip.db import Inetnum
from dn42_geoip.resolve import (
    GeofeedRow,
    blank_rows,
    country_rows,
    filter_rows,
    geofeed_url,
    merge,
    parse_geofeed,
)


def inetnum(
    prefix: str,
    country: list[str] | None = None,
    geofeed: list[str] | None = None,
    remarks: list[str] | None = None,
    mnt_by: list[str] | None = None,
) -> Inetnum:
    return Inetnum(
        ip_network(prefix), prefix, country or [], geofeed or [], remarks or [], mnt_by or []
    )


def row(prefix: str, country: str = "TW") -> GeofeedRow:
    return GeofeedRow(ip_network(prefix), country)


def test_geofeed_url_prefers_attribute() -> None:
    n = inetnum(
        "172.20.0.0/27",
        geofeed=["https://a.dn42/geofeed.csv"],
        remarks=["Geofeed https://b.example/geofeed.csv"],
    )
    assert geofeed_url(n) == "https://a.dn42/geofeed.csv"


def test_geofeed_url_from_remarks() -> None:
    n = inetnum(
        "172.20.0.0/27",
        remarks=["hello", "Geofeed OVER IANA URL https://b.example/geofeed.csv"],
    )
    assert geofeed_url(n) == "https://b.example/geofeed.csv"


def test_geofeed_url_missing() -> None:
    assert geofeed_url(inetnum("172.20.0.0/27", remarks=["Geofeed soon"])) is None


def test_parse_geofeed() -> None:
    text = (
        "\ufeff# comment\n"
        "\n"
        "172.20.0.0/28,tw,tw-tpe,Taipei,\n"
        "fd00::/48,JP\n"
        '172.20.0.16/28,US,US-CA,"San Jose, CA",95131\n'
        "172.20.0.33/28,TW,,,\n"
        "172.20.0.48/28,Taiwan,,,\n"
        "172.20.0.64/28,TW,Taipei,,\n"
    )
    rows, errors = parse_geofeed(text)
    assert rows == [
        GeofeedRow(ip_network("172.20.0.0/28"), "TW", "TW-TPE", "Taipei"),
        GeofeedRow(ip_network("fd00::/48"), "JP"),
        GeofeedRow(ip_network("172.20.0.16/28"), "US", "US-CA", "San Jose, CA", "95131"),
    ]
    assert [(e.line, e.reason) for e in errors] == [
        (6, "invalid prefix"),
        (7, "invalid country"),
        (8, "invalid region"),
    ]


def test_filter_rows_drops_out_of_scope() -> None:
    rows = [row("172.20.0.0/28"), row("172.21.0.0/28"), row("172.20.0.0/24"), row("fd00::/48")]
    kept = filter_rows(ip_network("172.20.0.0/26"), rows, [])
    assert kept == [row("172.20.0.0/28")]


def test_filter_rows_defers_to_more_specific_geofeed() -> None:
    owner = ip_network("172.20.0.0/24")
    child = ip_network("172.20.0.64/27")
    rows = [
        row("172.20.0.0/24"),
        row("172.20.0.64/27"),
        row("172.20.0.64/28"),
        row("172.20.0.128/27"),
    ]
    kept = filter_rows(owner, rows, [owner, child, ip_network("fd00::/48")])
    assert kept == [row("172.20.0.0/24"), row("172.20.0.128/27")]


def test_country_rows() -> None:
    nets = [
        inetnum("172.20.0.0/27", country=["tw"]),
        inetnum("172.20.0.32/27", country=["TW"], geofeed=["https://a.dn42/geofeed.csv"]),
        inetnum("172.20.0.64/27", country=["CN", "US"]),
        inetnum("172.20.0.96/27"),
        inetnum("172.20.0.128/27", country=["Taiwan"]),
        inetnum("172.20.0.160/27", country=["JP"], geofeed=["https://down.dn42/geofeed.csv"]),
    ]
    assert country_rows(nets, {"https://a.dn42/geofeed.csv"}) == [
        row("172.20.0.0/27"),
        row("172.20.0.160/27", "JP"),
    ]


def test_merge_country_overrides_same_prefix() -> None:
    geofeed = [
        row("172.20.0.0/24", "TW"),
        row("172.20.0.64/27", "TW"),
        row("172.20.0.64/27", "JP"),
        row("fd00::/48", "JP"),
    ]
    country = [row("172.20.0.64/27", "US")]
    assert merge(geofeed, country) == [
        row("172.20.0.0/24", "TW"),
        row("172.20.0.64/27", "US"),
        row("fd00::/48", "JP"),
    ]


def test_parse_geofeed_inline_comment() -> None:
    rows, errors = parse_geofeed("172.20.0.0/28,TW,TW-TPE,Taipei, # office\n# 172.20.0.16/28,JP\n")
    assert rows == [GeofeedRow(ip_network("172.20.0.0/28"), "TW", "TW-TPE", "Taipei")]
    assert errors == []


def test_parse_geofeed_field_count() -> None:
    rows, errors = parse_geofeed(
        "172.20.0.0/28\n172.20.0.16/28,JP,JP-13,Tokyo,100-0001,extra,more\n"
    )
    assert rows == [
        GeofeedRow(ip_network("172.20.0.0/28"), ""),
        GeofeedRow(ip_network("172.20.0.16/28"), "JP", "JP-13", "Tokyo", "100-0001"),
    ]
    assert errors == []


def test_parse_geofeed_drops_all_duplicates() -> None:
    text = "172.20.0.1,TW\nfd00:0::/48,JP\n172.20.0.1/32,JP\n172.20.0.16/28,TW\nfd00::/48,US\n"
    rows, errors = parse_geofeed(text)
    assert rows == [row("172.20.0.16/28")]
    assert [(e.line, e.reason) for e in errors] == [
        (1, "duplicate prefix"),
        (2, "duplicate prefix"),
        (3, "duplicate prefix"),
        (5, "duplicate prefix"),
    ]


def test_blank_rows() -> None:
    feed = "https://a.dn42/geofeed.csv"
    nets = [
        inetnum("172.20.0.0/14", mnt_by=["DN42-MNT"]),
        inetnum("172.20.51.96/27", mnt_by=["JERRY-MNT"]),
        inetnum("172.20.51.128/27", country=["CN", "US"]),
        inetnum("172.20.51.160/27", geofeed=["https://down.dn42/geofeed.csv"]),
        inetnum("172.20.51.192/27", country=["Taiwan"]),
        inetnum("172.22.254.0/24", country=["DE"]),
        inetnum("172.22.254.64/27"),
        inetnum("172.23.0.0/24", geofeed=[feed]),
        inetnum("172.23.0.64/27"),
        inetnum("172.21.0.0/27", country=["TW"]),
        inetnum("fd00::/48"),
    ]
    assert blank_rows(nets, {feed}) == [
        row("172.20.51.96/27", ""),
        row("172.20.51.128/27", ""),
        row("172.20.51.160/27", ""),
        row("172.20.51.192/27", ""),
        row("fd00::/48", ""),
    ]


def test_merge_blank_has_lowest_priority() -> None:
    assert merge(
        [row("172.20.0.0/27", "TW")],
        [row("172.20.0.32/27", "JP")],
        [row("172.20.0.0/27", ""), row("172.20.0.32/27", ""), row("172.20.0.64/27", "")],
    ) == [row("172.20.0.0/27", "TW"), row("172.20.0.32/27", "JP"), row("172.20.0.64/27", "")]
