from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .db import Inetnum
from .resolve import GeofeedRow, Network, most_specific


@dataclass(frozen=True)
class NextTraceRow:
    geo: GeofeedRow
    asn: str
    whois: str


def nexttrace_rows(
    rows: Iterable[GeofeedRow],
    inetnums: Iterable[Inetnum],
    routes: Mapping[Network, list[int]],
) -> list[NextTraceRow]:
    by_prefix = {n.prefix: n for n in inetnums}
    result = []
    for row in rows:
        origins = most_specific(row.prefix, routes) or []
        inetnum = most_specific(row.prefix, by_prefix)
        mnt_by = inetnum.mnt_by if inetnum else []
        result.append(
            NextTraceRow(
                row, ";".join(str(o) for o in origins), ";".join(m.strip() for m in mnt_by)
            )
        )
    return result
