from ipaddress import ip_network
from pathlib import Path

import pytest

from dn42_geoip.overrides import OverridesError, apply_overrides, load_overrides
from dn42_geoip.resolve import GeofeedRow

REPO_OVERRIDES = Path(__file__).parent.parent / "overrides.csv"


def row(prefix: str, country: str = "") -> GeofeedRow:
    return GeofeedRow(ip_network(prefix), country)


def test_apply_overrides_replaces_whole_range() -> None:
    rows = [
        row("172.20.0.0/26", "TW"),
        row("172.20.0.0/27", "TW"),
        row("172.20.0.0/28", "JP"),
        row("172.20.0.64/27", "US"),
        row("fd00::/48", "TW"),
    ]
    overrides = [row("172.20.0.0/27", "DE"), row("172.20.0.16/28")]
    assert apply_overrides(rows, overrides) == [
        row("172.20.0.0/26", "TW"),
        row("172.20.0.0/27", "DE"),
        row("172.20.0.16/28"),
        row("172.20.0.64/27", "US"),
        row("fd00::/48", "TW"),
    ]


def test_load_overrides_rejects_invalid(tmp_path: Path) -> None:
    path = tmp_path / "overrides.csv"
    path.write_text("172.20.0.0/27,DE,,,\n172.20.0.0/27,TW,,,\nbad\n", encoding="utf-8")
    with pytest.raises(OverridesError) as e:
        load_overrides(path)
    assert [(err.line, err.reason) for err in e.value.errors] == [
        (1, "duplicate prefix"),
        (2, "duplicate prefix"),
        (3, "invalid prefix"),
    ]


def test_repo_overrides_valid() -> None:
    load_overrides(REPO_OVERRIDES)
