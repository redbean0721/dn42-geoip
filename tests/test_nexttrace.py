from ipaddress import ip_network

from dn42_geoip.db import Inetnum
from dn42_geoip.nexttrace import NextTraceRow, nexttrace_rows
from dn42_geoip.resolve import GeofeedRow


def row(prefix: str) -> GeofeedRow:
    return GeofeedRow(ip_network(prefix), "TW")


def test_nexttrace_rows() -> None:
    inetnums = [
        Inetnum(ip_network("172.20.0.0/24"), "A", [], [], [], ["PARENT-MNT"]),
        Inetnum(ip_network("172.20.0.64/27"), "B", [], [], [], ["CHILD-MNT", " OTHER-MNT"]),
        Inetnum(ip_network("fd00::/48"), "C", [], [], []),
    ]
    routes = {
        ip_network("172.20.0.0/24"): [4242420001],
        ip_network("172.20.0.64/26"): [4242420002, 4242420003],
        ip_network("fd00::/48"): [4242420004],
    }
    rows = [
        row("172.20.0.0/28"),
        row("172.20.0.72/29"),
        row("172.21.0.0/24"),
        row("fd00:0:0:1::/64"),
    ]
    assert nexttrace_rows(rows, inetnums, routes) == [
        NextTraceRow(rows[0], "4242420001", "PARENT-MNT"),
        NextTraceRow(rows[1], "4242420002;4242420003", "CHILD-MNT;OTHER-MNT"),
        NextTraceRow(rows[2], "", ""),
        NextTraceRow(rows[3], "4242420004", ""),
    ]
