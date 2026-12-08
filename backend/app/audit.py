"""Structured audit lines for /api/ask (JSONL file, optional)."""

from __future__ import annotations

import hashlib
import json
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.settings import Settings


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _write_audit_record(settings: Settings, record: dict[str, Any]) -> None:
    path = settings.audit_log_file
    if path is None:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


@contextmanager
def audit_ask_span(settings: Settings, organization_id: int, question: str):
    """
    Wraps one /api/ask attempt. Mutate state dict with sql / row_count on success.
    Always writes one JSON line when audit_log_file is set.
    """
    t0 = time.perf_counter()
    state: dict[str, Any] = {}
    try:
        yield state
    except HTTPException as e:
        state["http_status"] = e.status_code
        d = e.detail
        state["error"] = d if isinstance(d, str) else str(d)
        raise
    except Exception as e:
        state["error"] = str(e)
        raise
    else:
        state["ok"] = True
    finally:
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        if settings.audit_log_file is not None:
            sql = state.get("sql")
            record: dict[str, Any] = {
                "ts": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "event": "ask",
                "organization_id": organization_id,
                "duration_ms": duration_ms,
                "ok": bool(state.get("ok")),
                "question_sha256": _sha256_text(question),
                "question_preview": question[:300],
                "row_count": state.get("row_count"),
                "sql_sha256": _sha256_text(sql) if isinstance(sql, str) else None,
            }
            if settings.audit_log_include_sql and isinstance(sql, str):
                record["sql"] = sql
            if state.get("http_status") is not None:
                record["http_status"] = state["http_status"]
            if state.get("error"):
                record["error"] = state["error"]
            if state.get("attempts") is not None:
                record["attempts"] = state["attempts"]

            _write_audit_record(settings, record)
