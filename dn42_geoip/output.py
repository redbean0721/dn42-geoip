import csv
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import TextIO

from .db import RegistryMeta
from .nexttrace import NextTraceRow
from .resolve import GeofeedRow


def _header(out: TextIO, meta: RegistryMeta, padding: str = "") -> None:
    generated = datetime.now(UTC).isoformat(timespec="seconds")
    out.write(f"# dn42 geofeed, generated {generated}{padding}\r\n")
    out.write(f"# registry commit {meta.commit}, synced {meta.synced_at}{padding}\r\n")


def write_geofeed(out: TextIO, rows: Iterable[GeofeedRow], meta: RegistryMeta) -> None:
    _header(out, meta)
    writer = csv.writer(out, lineterminator="\r\n")
    for row in rows:
        writer.writerow([row.prefix, row.country, row.region, row.city, ""])


def write_nexttrace(out: TextIO, rows: Iterable[NextTraceRow], meta: RegistryMeta) -> None:
    _header(out, meta, ",,,,")
    writer = csv.writer(out, lineterminator="\r\n")
    for row in rows:
        geo = row.geo
        writer.writerow([geo.prefix, geo.country, geo.region, geo.city, row.asn, row.whois])
