from collections.abc import Iterable
from pathlib import Path

from .resolve import GeofeedRow, ParseError, parse_geofeed, within


class OverridesError(Exception):
    def __init__(self, path: Path, errors: list[ParseError]) -> None:
        super().__init__(f"{path}: {len(errors)} invalid rows")
        self.errors = errors


def load_overrides(path: Path) -> list[GeofeedRow]:
    rows, errors = parse_geofeed(path.read_text(encoding="utf-8"))
    if errors:
        raise OverridesError(path, errors)
    return rows


def apply_overrides(
    rows: Iterable[GeofeedRow], overrides: Iterable[GeofeedRow]
) -> list[GeofeedRow]:
    overrides = list(overrides)
    kept = [r for r in rows if not any(within(r.prefix, o.prefix) for o in overrides)]
    return sorted(kept + overrides, key=lambda r: (r.prefix.version, r.prefix))
