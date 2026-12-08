from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from pathlib import Path

from app.settings import Settings


def _truncate_at_line_boundary(text: str, max_chars: int) -> str:
    """Avoid cutting CSV mid-row (which would corrupt the next parse)."""
    if len(text) <= max_chars:
        return text
    chunk = text[:max_chars]
    last_nl = chunk.rfind("\n")
    if last_nl > 0:
        return chunk[:last_nl]
    return chunk


def _question_words(question: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", question.lower()))


def _table_name_tokens(table: str) -> set[str]:
    parts = re.findall(r"[A-Z][a-z]+|[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)", table)
    if not parts:
        return {table.lower()}
    return {p.lower() for p in parts}


def _merge_pinned_with_ranked(
    grouped: dict[tuple[str, str], list[dict[str, str]]],
    pinned_raw: list[str],
    ranked_keys: list[tuple[str, str]],
    max_tables: int,
) -> list[tuple[str, str]]:
    """Pinned table names first (if present in CSV), then fill from ranked order."""
    selected: list[tuple[str, str]] = []
    seen_tbl: set[str] = set()
    for p in pinned_raw:
        for key in grouped:
            if key[1] == p and key[1] not in seen_tbl:
                selected.append(key)
                seen_tbl.add(key[1])
                break
    for key in ranked_keys:
        if len(selected) >= max_tables:
            break
        if key[1] in seen_tbl:
            continue
        selected.append(key)
        seen_tbl.add(key[1])
    return selected


def _score_table(table_name: str, column_names: list[str], words: set[str]) -> int:
    tn = table_name.lower()
    tt = _table_name_tokens(table_name)
    score = 0
    for w in words:
        if len(w) < 3:
            continue
        if w in tn:
            score += 2
        elif w in tt:
            score += 2
        elif len(w) >= 4 and any(w in t or t.startswith(w) for t in tt):
            score += 1
    col_blob = " ".join(column_names).lower()
    for w in words:
        if len(w) >= 4 and w in col_blob:
            score += 1
    return score


def _slice_schema_csv(path: Path, question: str, settings: Settings) -> str:
    words = _question_words(question)
    pinned_raw = [x.strip() for x in settings.schema_slice_always_tables.split(",") if x.strip()]
    max_tables = settings.schema_slice_max_tables

    with path.open(encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        if not fieldnames or "table_name" not in fieldnames:
            return path.read_text(encoding="utf-8", errors="replace")[: settings.max_llm_schema_chars]

        grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
        cols_by_table: dict[tuple[str, str], list[str]] = defaultdict(list)

        for row in reader:
            sch = row.get("schema_name") or row.get("schema") or "dbo"
            tbl = row.get("table_name") or ""
            if not tbl:
                continue
            key = (sch, tbl)
            grouped[key].append(row)
            cn = row.get("column_name") or ""
            if cn and cn not in cols_by_table[key]:
                cols_by_table[key].append(cn)

    if not grouped:
        return path.read_text(encoding="utf-8", errors="replace")[: settings.max_llm_schema_chars]

    scored: list[tuple[int, tuple[str, str]]] = []
    for key in grouped:
        sch, tbl = key
        sc = _score_table(tbl, cols_by_table[key], words)
        if tbl in {x.strip() for x in pinned_raw}:
            sc += 10_000
        scored.append((sc, key))

    scored.sort(key=lambda x: (-x[0], x[1][1]))
    ranked_keyword = [k for _, k in scored]

    slice_mode_note = "keyword"
    if settings.schema_slice_mode == "embedding":
        try:
            from app.schema_retrieval import rank_keys_by_embedding

            ranked_emb = rank_keys_by_embedding(
                path, question, grouped, cols_by_table, settings
            )
            selected_keys = _merge_pinned_with_ranked(
                grouped, pinned_raw, ranked_emb, max_tables
            )
            slice_mode_note = "embedding"
        except Exception:
            selected_keys = _merge_pinned_with_ranked(
                grouped, pinned_raw, ranked_keyword, max_tables
            )
            slice_mode_note = "keyword (embedding failed, fallback)"
    else:
        selected_keys = _merge_pinned_with_ranked(
            grouped, pinned_raw, ranked_keyword, max_tables
        )

    note = (
        f"\n-- schema excerpt: relevance-sliced ({len(selected_keys)} table candidates, "
        f"mode={slice_mode_note}; all pinned tables guaranteed; char budget without mid-row cut).\n"
    )
    budget = max(2048, settings.max_llm_schema_chars - len(note))

    pinned_set = {x.strip() for x in pinned_raw if x.strip()}
    pinned_keys = [k for k in selected_keys if k[1] in pinned_set]
    ranked_keys_only = [k for k in selected_keys if k[1] not in pinned_set]

    sio = io.StringIO()
    w = csv.DictWriter(sio, fieldnames=fieldnames, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    included_n = 0

    # Pass 1: always write every pinned table (may exceed soft budget — pins are mandatory).
    for key in pinned_keys:
        for row in grouped[key]:
            w.writerow(row)
        included_n += 1

    pin_size = len(sio.getvalue())
    effective_budget = max(budget, pin_size + 2048)

    # Pass 2: fill remaining budget with ranked tables.
    for key in ranked_keys_only:
        mark = sio.tell()
        for row in grouped[key]:
            w.writerow(row)
        if len(sio.getvalue()) > effective_budget:
            sio.seek(mark)
            sio.truncate()
            break
        included_n += 1

    text = sio.getvalue()
    if included_n == 0 or not text.strip():
        return _truncate_at_line_boundary(
            path.read_text(encoding="utf-8", errors="replace"),
            settings.max_llm_schema_chars,
        )
    # Prefer keeping full pin set even if slightly over configured max.
    out_budget = max(settings.max_llm_schema_chars, len(text) + len(note))
    return _truncate_at_line_boundary(text + note, out_budget)


def load_schema_snippet(settings: Settings, question: str | None = None) -> str:
    from app.schema_live import resolve_schema_csv_path

    path = resolve_schema_csv_path(settings)
    if path is None or not path.is_file():
        return "(No schema source: set SCHEMA_TABLES_CSV and/or SCHEMA_SOURCE=live)"

    if settings.schema_slice_enabled and question:
        return _slice_schema_csv(path, question, settings)

    text = path.read_text(encoding="utf-8", errors="replace")
    return _truncate_at_line_boundary(text, settings.max_llm_schema_chars)


def _score_golden_file(path: Path, block: str, words: set[str]) -> int:
    blob = f"{path.name} {block[:1500]}".lower()
    score = 0
    for w in words:
        if len(w) < 3:
            continue
        if w in blob:
            score += 2
    name_l = path.name.lower()
    if "milestone" in words and "milestone" in name_l:
        score += 100
    if "supplier" in words and "supplier" in name_l:
        score += 100
    if "unexplained" in words and "unexplained" in name_l:
        score += 100
    if "profit" in words and "profit" in name_l:
        score += 80
    if (
        ("quality" in words and "gate" in words)
        or "qg" in words
        or ("phase" in words and "delay" in words)
    ) and ("quality_gate" in name_l or "qg" in name_l):
        score += 100
    if "archive" in words or "closed" in words:
        if "archive" in name_l:
            score += 40
    if ("least" in words or "fewest" in words) and "least" in name_l:
        score += 40
    if (
        ("improving" in words or "deteriorating" in words or "trend" in words)
        and ("time" in words or "ontime" in name_l or "on_time" in name_l)
    ):
        score += 100
    if "phase" in words and "matched" in name_l:
        score += 40
    if "improving" in words and "ontime" in name_l:
        score += 40
    if ("delivery" in words or "defect" in words) and "supplier" in name_l:
        score += 80
    if ("increasing" in words or "mom" in name_l) and (
        "delivery" in name_l or "defect" in name_l
    ):
        score += 60
    if ("profit" in words or "customer" in words) and "profit" in name_l:
        score += 80
    if ("task" in words and "type" in words) and "task" in name_l:
        score += 80
    if "predictable" in words and "phase" in name_l:
        score += 100
    if "reliability" in words and ("pm" in name_l or "delivery" in name_l):
        score += 80
    if ("probability" in words or "on" in words) and "predicted" in name_l:
        score += 80
    return score


def load_golden_few_shot(settings: Settings, question: str | None = None) -> str:
    directory = settings.golden_queries_dir
    if directory is None or not directory.is_dir():
        return ""
    words = _question_words(question) if question else set()
    candidates: list[tuple[int, Path, str]] = []
    for path in directory.glob("*.sql"):
        if path.name.startswith("00_") or path.name.startswith("11_"):
            continue
        block = path.read_text(encoding="utf-8", errors="replace").strip()
        score = _score_golden_file(path, block, words) if words else 0
        candidates.append((score, path, block))

    if words:
        candidates.sort(key=lambda x: (-x[0], x[1].name))
    else:
        candidates.sort(key=lambda x: x[1].name)

    parts: list[str] = []
    total = 0
    max_examples = getattr(settings, "max_exploratory_golden_examples", 3)
    taken = 0
    for score, path, block in candidates:
        # Prefer positively scored matches; skip zero-score fillers when question is set
        if words and score <= 0 and taken > 0:
            continue
        if taken >= max_examples:
            break
        header = f"-- FILE: {path.name}\n{block}"
        if total + len(header) > settings.max_llm_golden_chars:
            break
        parts.append(header)
        total += len(header)
        taken += 1
    return "\n\n".join(parts)
