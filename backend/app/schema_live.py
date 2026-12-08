"""Refresh exploratory schema from live SQL Server INFORMATION_SCHEMA."""

from __future__ import annotations

import csv
import time
from pathlib import Path

from app.db import run_query
from app.settings import Settings

_COLUMNS_SQL = """
SELECT
    TABLE_SCHEMA,
    TABLE_NAME,
    ORDINAL_POSITION,
    COLUMN_NAME,
    DATA_TYPE,
    CHARACTER_MAXIMUM_LENGTH,
    NUMERIC_PRECISION,
    NUMERIC_SCALE,
    CASE WHEN IS_NULLABLE = N'YES' THEN 1 ELSE 0 END,
    COLUMN_DEFAULT
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = N'dbo'
ORDER BY TABLE_NAME, ORDINAL_POSITION
"""

_CSV_FIELDS = [
    "schema_name",
    "table_name",
    "ordinal",
    "column_name",
    "data_type",
    "max_length",
    "precision",
    "scale",
    "is_nullable",
    "default_definition",
]

_cache: dict[str, tuple[float, Path]] = {}


def _csv_path(settings: Settings) -> Path:
    raw = settings.schema_tables_csv
    if raw is not None:
        p = Path(raw)
        if not p.is_absolute():
            p = Path(__file__).resolve().parent.parent / p
        return p
    return Path(__file__).resolve().parent.parent.parent / "schema_exports" / "live_tables_columns.csv"


def fetch_information_schema_rows(settings: Settings) -> list[tuple]:
    _cols, rows = run_query(settings, _COLUMNS_SQL, max_rows=20000)
    return rows


def write_schema_csv(path: Path, rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(_CSV_FIELDS)
        for r in rows:
            w.writerow(list(r))


def refresh_schema_csv(settings: Settings, *, dest: Path | None = None) -> Path:
    path = dest or _csv_path(settings)
    rows = fetch_information_schema_rows(settings)
    write_schema_csv(path, rows)
    _cache["live"] = (time.monotonic(), path)
    return path


def resolve_schema_csv_path(settings: Settings) -> Path | None:
    """
    csv: use SCHEMA_TABLES_CSV.
    live: refresh from SQL Server when cache is stale, then use that file.
    """
    mode = (settings.schema_source or "csv").strip().lower()
    configured = settings.schema_tables_csv
    if mode != "live":
        if configured is None:
            return None
        p = Path(configured)
        return p if p.is_file() else None

    ttl = max(30, int(settings.schema_live_ttl_seconds))
    now = time.monotonic()
    hit = _cache.get("live")
    dest = _csv_path(settings)
    if hit and (now - hit[0]) < ttl and hit[1].is_file():
        return hit[1]
    try:
        return refresh_schema_csv(settings, dest=dest)
    except Exception:
        if dest.is_file():
            return dest
        if configured is not None:
            p = Path(configured)
            if p.is_file():
                return p
        raise


if __name__ == "__main__":
    s = Settings()
    out = refresh_schema_csv(s)
    print(f"wrote {out}")
