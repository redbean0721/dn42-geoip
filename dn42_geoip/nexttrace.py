from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .db import Inetnum
from .resolve import GeofeedRow, Network


@dataclass(frozen=True)
class NextTraceRow:
    geo: GeofeedRow
    asn: str
    whois: str


def _most_specific[T](prefix: Network, table: Mapping[Network, T]) -> T | None:
    for length in range(prefix.prefixlen, -1, -1):
        found = table.get(prefix.supernet(new_prefix=length))
        if found is not None:
            return found
    return None


def nexttrace_rows(
    rows: Iterable[GeofeedRow],
    inetnums: Iterable[Inetnum],
    routes: Mapping[Network, list[int]],
) -> list[NextTraceRow]:
    by_prefix = {n.prefix: n for n in inetnums}
    result = []
    for row in rows:
        origins = _most_specific(row.prefix, routes) or []
        inetnum = _most_specific(row.prefix, by_prefix)
        mnt_by = inetnum.mnt_by if inetnum else []
        result.append(
            NextTraceRow(
                row, ";".join(str(o) for o in origins), ";".join(m.strip() for m in mnt_by)
            )
        )
    return result
