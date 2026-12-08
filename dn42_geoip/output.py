import csv
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import TextIO

from .db import RegistryMeta
from .resolve import GeofeedRow


def write_geofeed(out: TextIO, rows: Iterable[GeofeedRow], meta: RegistryMeta) -> None:
    out.write(f"# dn42 geofeed, generated {datetime.now(UTC).isoformat(timespec='seconds')}\r\n")
    out.write(f"# registry commit {meta.commit}, synced {meta.synced_at}\r\n")
    writer = csv.writer(out, lineterminator="\r\n")
    for row in rows:
        writer.writerow([row.prefix, row.country, row.region, row.city, ""])
