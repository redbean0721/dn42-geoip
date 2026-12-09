import io
from datetime import UTC, datetime
from ipaddress import ip_network

from dn42_geoip.db import RegistryMeta
from dn42_geoip.nexttrace import NextTraceRow
from dn42_geoip.output import write_geofeed, write_nexttrace
from dn42_geoip.resolve import GeofeedRow


def test_write_geofeed() -> None:
    meta = RegistryMeta(1, "abc123", None, datetime(2026, 12, 1, tzinfo=UTC), 100)
    rows = [
        GeofeedRow(ip_network("172.20.0.0/28"), "TW", "TW-TPE", "Taipei", "100"),
        GeofeedRow(ip_network("172.20.0.16/28"), "US", "US-CA", "San Jose, CA"),
        GeofeedRow(ip_network("fd00::/48"), ""),
    ]
    out = io.StringIO(newline="")
    write_geofeed(out, rows, meta)
    lines = out.getvalue().split("\r\n")
    assert lines[0].startswith("# dn42 geofeed, generated ")
    assert lines[1] == "# registry commit abc123, synced 2026-12-01 00:00:00+00:00"
    assert lines[2:] == [
        "172.20.0.0/28,TW,TW-TPE,Taipei,",
        '172.20.0.16/28,US,US-CA,"San Jose, CA",',
        "fd00::/48,,,,",
        "",
    ]


def test_write_nexttrace() -> None:
    meta = RegistryMeta(1, "abc123", None, datetime(2026, 12, 1, tzinfo=UTC), 100)
    rows = [
        NextTraceRow(
            GeofeedRow(ip_network("172.20.0.0/28"), "TW", "TW-TPE", "Taipei"),
            "4242420001;4242420002",
            "A-MNT;B-MNT",
        ),
        NextTraceRow(GeofeedRow(ip_network("fd00::/48"), "JP"), "", ""),
    ]
    out = io.StringIO(newline="")
    write_nexttrace(out, rows, meta)
    lines = out.getvalue().split("\r\n")
    assert all(len(line.split(",")) == 6 for line in lines[:-1])
    assert lines[0].startswith("# dn42 geofeed, generated ")
    assert lines[0].endswith(",,,,")
    assert lines[1:] == [
        "# registry commit abc123, synced 2026-12-01 00:00:00+00:00,,,,",
        "172.20.0.0/28,TW,TW-TPE,Taipei,4242420001;4242420002,A-MNT;B-MNT",
        "fd00::/48,JP,,,,",
        "",
    ]
