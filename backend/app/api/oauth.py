"""T3/S1: Optional OAuth 2.0 (RFC 9728 + RFC 8414 + PKCE) adapter for MCP clients."""

from __future__ import annotations

import base64
import hashlib
import html
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import OAuthClient, OAuthCode
from app.db.session import get_db
from app.domain import services
from app.domain.exceptions import DomainError
from app.domain.rate_limit import rate_limiter
from app.domain.security import hash_token

router = APIRouter(tags=["oauth"])
DBDep = Annotated[Session, Depends(get_db)]


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _pkce_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def protected_resource_metadata() -> dict[str, Any]:
    base = get_settings().public_base_url.rstrip("/")
    return {
        "resource": f"{base}/mcp",
        "authorization_servers": [base],
        "scopes_supported": ["orders"],
        "bearer_methods_supported": ["header"],
    }


@router.get("/.well-known/oauth-authorization-server")
def auth_server_metadata() -> dict[str, Any]:
    base = get_settings().public_base_url.rstrip("/")
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": ["orders"],
    }


def _require_client(db: Any, client_id: str, redirect_uri: str) -> OAuthClient:
    """The code may only go to a redirect_uri this client registered."""
    client = db.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))
    if client is None or redirect_uri not in (client.redirect_uris or []):
        raise DomainError("VALIDATION_ERROR", "Unknown client_id or redirect_uri.", status_code=400)
    return client


@router.post("/oauth/register")
def register_client(payload: dict[str, Any], db: DBDep) -> dict[str, Any]:
    redirect_uris = payload.get("redirect_uris") or []
    if not isinstance(redirect_uris, list) or not redirect_uris:
        raise DomainError("VALIDATION_ERROR", "redirect_uris must be a non-empty list.", status_code=422)
    for uri in redirect_uris:
        parts = urlparse(str(uri))
        local = parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")
        if parts.scheme in ("", "http", "javascript", "data", "file", "vbscript") and not local:
            raise DomainError("VALIDATION_ERROR", "redirect_uri must be https or localhost.", status_code=422)
    client_id = f"mcp_{secrets.token_urlsafe(12)}"
    client_name = str(payload.get("client_name") or "MCP Client")[:160]
    db.add(OAuthClient(client_id=client_id, client_name=client_name, redirect_uris=[str(u) for u in redirect_uris]))
    db.commit()
    return {
        "client_id": client_id,
        "client_name": client_name,
        "redirect_uris": redirect_uris,
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
    }


@router.get("/oauth/authorize", response_class=HTMLResponse)
def authorize_form(
    db: DBDep,
    client_id: Annotated[str, Query()],
    redirect_uri: Annotated[str, Query()],
    code_challenge: Annotated[str, Query()],
    state: Annotated[str, Query()] = "",
    scope: Annotated[str, Query()] = "orders",
    resource: Annotated[str, Query()] = "",
    code_challenge_method: Annotated[str, Query()] = "S256",
) -> HTMLResponse:
    if code_challenge_method != "S256":
        raise DomainError("VALIDATION_ERROR", "Only PKCE S256 is supported.", status_code=400)
    client = _require_client(db, client_id, redirect_uri)
    esc = html.escape
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Authorize Twiggy Genie MCP</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #F7F6F3; color: #1C2321; display:grid; place-items:center; min-height:100vh; margin:0; }}
  form {{ background:#fff; border:1px solid #EAEAEA; border-radius:8px; padding:28px; width:360px; }}
  label {{ display:block; font-size:13px; margin:12px 0 4px; color:#4A4F4D; }}
  input {{ width:100%; padding:9px; border:1px solid #D4D4D4; border-radius:4px; box-sizing:border-box; }}
  button {{ margin-top:18px; width:100%; padding:10px; background:#1F6F4A; color:#fff; border:0; border-radius:4px; font-weight:600; cursor:pointer; }}
  p {{ font-size:13px; color:#666; line-height:1.5; }}
</style></head>
<body><form method="post" action="/oauth/authorize">
  <h2 style="margin:0 0 6px;">Connect Twiggy Genie</h2>
  <p>Client <strong>{esc(client.client_name)}</strong> requests scope <code>{esc(scope)}</code>. You will be sent to <strong>{esc(urlparse(redirect_uri).netloc or redirect_uri)}</strong>. Continue only if you started this.</p>
  <input type="hidden" name="client_id" value="{esc(client_id)}">
  <input type="hidden" name="redirect_uri" value="{esc(redirect_uri)}">
  <input type="hidden" name="code_challenge" value="{esc(code_challenge)}">
  <input type="hidden" name="state" value="{esc(state)}">
  <input type="hidden" name="scope" value="{esc(scope)}">
  <input type="hidden" name="resource" value="{esc(resource)}">
  <label for="email">Account email</label>
  <input id="email" name="email" type="email" required placeholder="you@example.com">
  <label for="password">Password</label>
  <input id="password" name="password" type="password" required>
  <button type="submit">Approve &amp; Connect</button>
</form></body></html>"""
    return HTMLResponse(content=body)


@router.post("/oauth/authorize")
def authorize_submit(
    db: DBDep,
    client_id: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    code_challenge: Annotated[str, Form()],
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    state: Annotated[str, Form()] = "",
    scope: Annotated[str, Form()] = "orders",
    resource: Annotated[str, Form()] = "",
) -> RedirectResponse:
    _require_client(db, client_id, redirect_uri)
    rate_limiter.check(f"oauth:{email.lower()}", get_settings().rate_limit_auth_per_min)
    auth = services.login_user(db, email=email, password=password)
    user_id = auth["user"]["id"]
    raw_code = f"oc_{secrets.token_urlsafe(24)}"
    db.add(
        OAuthCode(
            code_hash=hash_token(raw_code),
            client_id=client_id,
            user_id=user_id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            scope=scope or "orders",
            resource=resource or None,
            expires_at=_utcnow() + timedelta(minutes=5),
        )
    )
    db.commit()
    params = {"code": raw_code}
    if state:
        params["state"] = state
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(url=f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)


@router.post("/oauth/token")
def exchange_token(
    db: DBDep,
    grant_type: Annotated[str, Form()],
    code: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    code_verifier: Annotated[str, Form()],
    client_id: Annotated[str, Form()] = "",
) -> dict[str, Any]:
    if grant_type != "authorization_code":
        raise DomainError("VALIDATION_ERROR", "Unsupported grant_type.", status_code=400)
    row = db.get(OAuthCode, hash_token(code))
    if row is None or row.used_at is not None:
        raise DomainError("INVALID_GRANT", "Authorization code is invalid or already used.", status_code=400)
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
    if exp <= _utcnow():
        raise DomainError("INVALID_GRANT", "Authorization code expired.", status_code=400)
    if row.redirect_uri != redirect_uri:
        raise DomainError("INVALID_GRANT", "redirect_uri mismatch.", status_code=400)
    if client_id and row.client_id != client_id:
        raise DomainError("INVALID_GRANT", "client_id mismatch.", status_code=400)
    if _pkce_s256(code_verifier) != row.code_challenge:
        raise DomainError("INVALID_GRANT", "PKCE verification failed.", status_code=400)

    row.used_at = _utcnow()
    db.commit()
    access_token = services.issue_token_for_user(
        db,
        row.user_id,
        label="oauth",
        ttl_hours=get_settings().token_ttl_hours,
        scopes=(row.scope or "orders").split(),
    )
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": get_settings().token_ttl_hours * 3600,
        "scope": row.scope or "orders",
    }
