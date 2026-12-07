from .config import Settings
from .db import connect, read_inetnums, read_meta


def main() -> None:
    settings = Settings()
    with connect(settings.database_url.get_secret_value()) as conn:
        meta = read_meta(conn)
        inetnums = read_inetnums(conn)

    print(f"commit {meta.commit} ({meta.commit_time}), synced {meta.synced_at}")
    for version in (4, 6):
        nets = [n for n in inetnums if n.prefix.version == version]
        with_country = sum(1 for n in nets if n.country)
        multi_country = sum(1 for n in nets if len(n.country) > 1)
        with_geofeed = sum(1 for n in nets if n.geofeed)
        with_remarks = sum(
            1 for n in nets if any(r.lower().startswith("geofeed") for r in n.remarks)
        )
        print(
            f"v{version}: {len(nets)} total, {with_country} country "
            f"({multi_country} multiple), {with_geofeed} geofeed, {with_remarks} remarks geofeed"
        )


if __name__ == "__main__":
    main()
