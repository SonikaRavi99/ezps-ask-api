"""Optional governance test: restrict /api/ask to specific organisation IDs."""

from __future__ import annotations

from fastapi import HTTPException

from app.settings import Settings


def parse_allowed_organization_ids(settings: Settings) -> frozenset[int] | None:
    """
    When ASK_ALLOWED_ORGANIZATION_IDS is non-empty (CSV of positive ints),
    only those organisation IDs may use /api/ask. Empty means no restriction.
    """
    raw = settings.ask_allowed_organization_ids.strip()
    if not raw:
        return None
    out: set[int] = set()
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        try:
            oid = int(p)
        except ValueError as e:
            raise ValueError(
                f"ASK_ALLOWED_ORGANIZATION_IDS must be comma-separated integers; invalid segment: {p!r}"
            ) from e
        if oid < 1:
            raise ValueError("ASK_ALLOWED_ORGANIZATION_IDS values must be >= 1")
        out.add(oid)
    if not out:
        return None
    return frozenset(out)


def enforce_ask_organization_allowed(settings: Settings, organization_id: int) -> None:
    try:
        allowed = parse_allowed_organization_ids(settings)
    except ValueError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Server misconfiguration (ASK_ALLOWED_ORGANIZATION_IDS): {e}",
        ) from e
    if allowed is None:
        return
    if organization_id not in allowed:
        allowed_s = ", ".join(str(x) for x in sorted(allowed))
        raise HTTPException(
            status_code=403,
            detail=(
                "This deployment is restricted to specific organisation IDs for governance testing. "
                f"organisation_id {organization_id} is not allowed. "
                f"Allowed: {allowed_s}. "
                "Resolve the correct tenant via POST /api/auth/resolve-employee or use a token for an allowed org."
            ),
        )
