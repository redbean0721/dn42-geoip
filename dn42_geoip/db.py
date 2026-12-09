from dataclasses import dataclass, field
from datetime import datetime
from ipaddress import IPv4Network, IPv6Network
from typing import Any

import psycopg

SCHEMA_VERSION = 1


class SchemaVersionError(RuntimeError):
    pass


@dataclass(frozen=True)
class RegistryMeta:
    schema_version: int
    commit: str | None
    commit_time: datetime | None
    synced_at: datetime | None
    object_count: int


@dataclass(frozen=True)
class Inetnum:
    prefix: IPv4Network | IPv6Network
    key: str
    country: list[str]
    geofeed: list[str]
    remarks: list[str]
    mnt_by: list[str] = field(default_factory=list)


def connect(conninfo: str) -> psycopg.Connection[Any]:
    return psycopg.connect(
        conninfo,
        connect_timeout=10,
        application_name="dn42-geoip",
        options="-c statement_timeout=60s",
    )


def read_meta(conn: psycopg.Connection[Any]) -> RegistryMeta:
    row = conn.execute(
        "SELECT schema_version, commit, commit_time, synced_at, object_count FROM registry.meta"
    ).fetchone()
    if row is None:
        raise SchemaVersionError("registry.meta is empty")
    meta = RegistryMeta(*row)
    if meta.schema_version != SCHEMA_VERSION:
        raise SchemaVersionError(
            f"registry schema version {meta.schema_version}, expected {SCHEMA_VERSION}"
        )
    return meta


def read_inetnums(conn: psycopg.Connection[Any]) -> list[Inetnum]:
    rows = conn.execute(
        """
        SELECT i.prefix,
               i.key,
               coalesce(o.attrs -> 'country', '[]'),
               coalesce(o.attrs -> 'geofeed', '[]'),
               coalesce(o.attrs -> 'remarks', '[]'),
               coalesce(o.attrs -> 'mnt-by', '[]')
        FROM registry.inetnum i
        JOIN registry.object o ON o.type = i.type AND o.key = i.key
        ORDER BY i.prefix
        """
    ).fetchall()
    return [Inetnum(*row) for row in rows]


def read_routes(conn: psycopg.Connection[Any]) -> dict[IPv4Network | IPv6Network, list[int]]:
    rows = conn.execute(
        """
        SELECT prefix, array_agg(DISTINCT origin ORDER BY origin)
        FROM registry.route
        GROUP BY prefix
        """
    ).fetchall()
    return {prefix: origins for prefix, origins in rows}
