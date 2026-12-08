"""JWT bearer: verify token, then resolve tenant and role from dbo.User."""

from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.employee_resolve import EmployeeOrgMatch, find_users_by_login
from app.settings import Settings
from app.tenant_scope import parse_allowed_organization_ids

security = HTTPBearer(auto_error=False)

_jwks_cache: dict[str, tuple[float, dict]] = {}


@dataclass(frozen=True)
class AuthPrincipal:
    organization_id: int
    user_id: int | None = None
    username: str | None = None
    role_id: int | None = None
    role_name: str | None = None
    is_admin: bool = False


def auth_requires_jwt(settings: Settings) -> bool:
    return settings.auth_mode.strip().lower() == "jwt"


def _fetch_jwks(url: str) -> dict:
    now = time.monotonic()
    hit = _jwks_cache.get(url)
    if hit and (now - hit[0]) < 3600:
        return hit[1]
    with urllib.request.urlopen(url, timeout=10) as resp:  # noqa: S310
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict) or "keys" not in data:
        raise HTTPException(status_code=500, detail="JWKS response is invalid")
    _jwks_cache[url] = (now, data)
    return data


def _decode_payload(
    credentials: HTTPAuthorizationCredentials | None,
    settings: Settings,
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authorization header required: Bearer <token>",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    jwks_url = settings.jwt_jwks_url.strip()
    secret = settings.jwt_secret.strip()
    decode_kwargs: dict = {}
    if settings.jwt_issuer.strip():
        decode_kwargs["issuer"] = settings.jwt_issuer.strip()
    if settings.jwt_audience.strip():
        decode_kwargs["audience"] = settings.jwt_audience.strip()

    try:
        if jwks_url:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            jwks = _fetch_jwks(jwks_url)
            keys = jwks.get("keys") or []
            key = next((k for k in keys if k.get("kid") == kid), None)
            if key is None and len(keys) == 1:
                key = keys[0]
            if key is None:
                raise HTTPException(status_code=401, detail="No matching JWKS key for token")
            alg = header.get("alg") or "RS256"
            return jwt.decode(token, key, algorithms=[alg], **decode_kwargs)
        if secret:
            return jwt.decode(
                token,
                secret,
                algorithms=[settings.jwt_algorithm],
                **decode_kwargs,
            )
    except HTTPException:
        raise
    except JWTError as e:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e

    raise HTTPException(
        status_code=500,
        detail="AUTH_MODE=jwt requires JWT_JWKS_URL (IdP) or JWT_SECRET",
    )


def _login_from_payload(payload: dict, settings: Settings) -> str:
    keys = [
        settings.jwt_email_claim,
        "email",
        "preferred_username",
        "upn",
        "unique_name",
    ]
    seen: set[str] = set()
    for k in keys:
        name = (k or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        raw = payload.get(name)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    raise HTTPException(
        status_code=401,
        detail=f"Token missing identity claim ({settings.jwt_email_claim} / email / upn)",
    )


def _pick_user_match(matches: list[EmployeeOrgMatch], settings: Settings) -> EmployeeOrgMatch:
    if not matches:
        raise HTTPException(
            status_code=403,
            detail="Authenticated identity is not an EZPS user (Email1/Email2/Username).",
        )
    allowed = parse_allowed_organization_ids(settings)
    if allowed is not None:
        matches = [m for m in matches if m.organization_id in allowed]
        if not matches:
            raise HTTPException(
                status_code=403,
                detail="User organisation is not in ASK_ALLOWED_ORGANIZATION_IDS.",
            )
    if len(matches) > 1:
        raise HTTPException(
            status_code=409,
            detail="Multiple EZPS users match this identity; ask an admin to unique the email/username.",
        )
    return matches[0]


def resolve_principal(
    settings: Settings,
    credentials: HTTPAuthorizationCredentials | None,
) -> AuthPrincipal:
    payload = _decode_payload(credentials, settings)
    login = _login_from_payload(payload, settings)
    match = _pick_user_match(find_users_by_login(settings, login), settings)
    return AuthPrincipal(
        organization_id=match.organization_id,
        user_id=match.user_id,
        username=match.username,
        role_id=match.user_role_id,
        role_name=match.user_role_name,
    )


def decode_bearer_organization_id(
    credentials: HTTPAuthorizationCredentials | None,
    settings: Settings,
) -> int:
    """Legacy: tenant from token claim (not used when AUTH_MODE=jwt)."""
    if not settings.jwt_secret.strip() and not settings.jwt_jwks_url.strip():
        raise HTTPException(status_code=500, detail="Bearer decode called without JWT keys")
    payload = _decode_payload(credentials, settings)
    raw = payload.get(settings.jwt_organization_claim)
    if raw is None:
        raise HTTPException(
            status_code=401,
            detail=f"Token missing claim: {settings.jwt_organization_claim}",
        )
    try:
        oid = int(raw)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="organization_id claim must be an integer",
        ) from None
    if oid < 1:
        raise HTTPException(status_code=401, detail="organization_id must be >= 1")
    return oid


def decode_bearer_roles(
    credentials: HTTPAuthorizationCredentials | None,
    settings: Settings,
) -> set[str]:
    payload = _decode_payload(credentials, settings)
    raw = payload.get(settings.jwt_role_claim)
    if raw is None:
        return set()
    if isinstance(raw, str):
        return {x.strip().lower() for x in raw.split(",") if x.strip()}
    if isinstance(raw, Iterable):
        out: set[str] = set()
        for item in raw:
            if item is None:
                continue
            s = str(item).strip().lower()
            if s:
                out.add(s)
        return out
    s = str(raw).strip().lower()
    return {s} if s else set()


def enforce_required_roles(
    credentials: HTTPAuthorizationCredentials | None,
    settings: Settings,
) -> None:
    required = {x.strip().lower() for x in settings.jwt_required_roles.split(",") if x.strip()}
    if not required:
        return
    token_roles = decode_bearer_roles(credentials, settings)
    if token_roles & required:
        return
    raise HTTPException(
        status_code=403,
        detail=(
            "Forbidden: token role is not allowed for this endpoint. "
            f"Required one of: {', '.join(sorted(required))}."
        ),
    )
