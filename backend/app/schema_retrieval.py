"""Embedding-based table ranking for schema slicing (same API provider as LLM)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_openai import OpenAIEmbeddings

from app.settings import Settings

SliceMode = Literal["keyword", "embedding"]

# module cache: cache_key -> TableVectorIndex
_cache: dict[str, "TableVectorIndex"] = {}


@dataclass
class TableVectorIndex:
    keys: list[tuple[str, str]]
    embeddings: list[list[float]]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _make_embeddings(settings: Settings):
    provider = settings.llm_provider.lower().strip()
    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        return OpenAIEmbeddings(
            openai_api_key=settings.openai_api_key,
            model=settings.openai_embedding_model,
        )
    if provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return GoogleGenerativeAIEmbeddings(
            google_api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
        )
    raise RuntimeError("LLM_PROVIDER must be 'openai' or 'gemini'")


def _table_doc(schema: str, table: str, columns: list[str]) -> str:
    cols = ", ".join(columns[:120])
    return (
        f"Microsoft SQL Server table [{schema}].[{table}]. "
        f"Column names: {cols}"
    )


def _cache_key(path: Path, settings: Settings) -> str:
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        mtime = 0
    return (
        f"{path.resolve()}|{mtime}|{settings.llm_provider}|"
        f"{settings.openai_embedding_model}|{settings.gemini_embedding_model}"
    )


def load_or_build_table_index(
    path: Path,
    grouped: dict[tuple[str, str], list[dict]],
    cols_by_table: dict[tuple[str, str], list[str]],
    settings: Settings,
) -> TableVectorIndex:
    ck = _cache_key(path, settings)
    if ck in _cache:
        return _cache[ck]

    keys = list(grouped.keys())
    docs = [_table_doc(k[0], k[1], cols_by_table[k]) for k in keys]

    emb = _make_embeddings(settings)
    # API batching
    vectors = emb.embed_documents(docs)
    idx = TableVectorIndex(keys=keys, embeddings=vectors)
    _cache[ck] = idx
    return idx


def rank_keys_by_embedding(
    path: Path,
    question: str,
    grouped: dict[tuple[str, str], list[dict]],
    cols_by_table: dict[tuple[str, str], list[str]],
    settings: Settings,
) -> list[tuple[str, str]]:
    """Return all table keys sorted by descending cosine similarity to the question."""
    idx = load_or_build_table_index(path, grouped, cols_by_table, settings)
    emb = _make_embeddings(settings)
    qv = emb.embed_query(question)
    scored: list[tuple[float, tuple[str, str]]] = []
    for key, vec in zip(idx.keys, idx.embeddings, strict=True):
        scored.append((_cosine(qv, vec), key))
    scored.sort(key=lambda x: -x[0])
    return [k for _, k in scored]
