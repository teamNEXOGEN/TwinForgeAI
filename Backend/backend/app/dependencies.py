"""FastAPI dependencies: per-session twins, RBAC Bearer token verification, and WebSocket room lookup."""
from __future__ import annotations

import asyncio
import hmac
import ipaddress
from typing import Literal, Optional

from fastapi import Depends, Request, WebSocket

from .config import (
    DEFAULT_JUDGE_TOKEN,
    DEFAULT_OPERATOR_TOKEN,
    Settings,
    extract_hostname,
    is_localhost_host,
)
from .core.errors import ForbiddenError, UnauthorizedError
from .core.middleware import SESSION_COOKIE_NAME, resolve_session_id, sanitize_session_id
from .services.approval_service import ApprovalService
from .services.broadcast import ConnectionManager
from .services.engine_service import EngineService
from .services.replay_service import ReplayService
from .services.scenario_service import ScenarioService
from .services.session_manager import SessionManager, TwinSession
from .storage.repository import Repository

Role = Literal["viewer", "operator", "judge"]


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_sessions(request: Request) -> SessionManager:
    return request.app.state.sessions


async def get_session(request: Request) -> TwinSession:
    sessions: Optional[SessionManager] = getattr(request.app.state, "sessions", None)
    if sessions is None:
        raise RuntimeError("SessionManager not initialized")
    sid = getattr(request.state, "session_id", None)
    if not sid:
        sid, _ = resolve_session_id(request)
    return await sessions.get_or_create(sid)


def get_engine(session: TwinSession = Depends(get_session)) -> EngineService:
    return session.engine


def get_replay(session: TwinSession = Depends(get_session)) -> ReplayService:
    return session.replay


def get_scenarios(session: TwinSession = Depends(get_session)) -> ScenarioService:
    return session.scenarios


def get_approvals(session: TwinSession = Depends(get_session)) -> ApprovalService:
    return session.approvals


def get_session_lock(session: TwinSession = Depends(get_session)) -> asyncio.Lock:
    return session.lock


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_manager(request: Request) -> ConnectionManager:
    return request.app.state.manager


def is_localhost_request(request: Request) -> bool:
    """Check whether the incoming HTTP request originates from and targets localhost."""
    headers = getattr(request, "headers", None) or {}
    for hdr_name in ("Origin", "X-Forwarded-Host", "Host"):
        raw = headers.get(hdr_name) or headers.get(hdr_name.lower())
        if raw and not is_localhost_host(raw):
            return False

    fwd_for = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for") or ""
    if fwd_for:
        first_ip = extract_hostname(fwd_for.split(",", 1)[0])
        if first_ip:
            try:
                ip_obj = ipaddress.ip_address(first_ip)
                # Docker Linux bridge gateway (172.16.0.0/12 / 192.168.65.x Docker Desktop) may appear when curled via localhost:5173
                if not ip_obj.is_loopback and not ip_obj.is_private:
                    return False
                if ip_obj.is_private and not _is_container_bridge_ip(ip_obj):
                    return False
            except ValueError:
                if not is_localhost_host(first_ip):
                    return False

    client = getattr(request, "client", None)
    client_host = extract_hostname(getattr(client, "host", None))
    if client_host and client_host not in ("testclient", "testserver", "localhost"):
        try:
            c_ip = ipaddress.ip_address(client_host)
            if not c_ip.is_loopback and not _is_container_bridge_ip(c_ip):
                return False
        except ValueError:
            if not is_localhost_host(client_host):
                return False

    return True


def _is_container_bridge_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Allow loopback Docker/podman bridge hops only when Host/Origin already confirmed localhost."""
    return isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in ipaddress.ip_network("172.16.0.0/12")


def resolve_role(request: Request) -> Optional[Role]:
    """Resolve role from Authorization: Bearer <token>. Returns 'viewer' when omitted; None if invalid token."""
    settings: Settings = request.app.state.settings
    auth = request.headers.get("Authorization") or ""
    if not auth.strip():
        return "viewer"
    parts = auth.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    if not token:
        return None

    matched_role: Optional[Role] = None
    for role_name, configured in (
        ("judge", settings.judge_token),
        ("operator", settings.operator_token),
        ("viewer", settings.viewer_token),
    ):
        if configured and hmac.compare_digest(token, configured):
            matched_role = role_name  # type: ignore[assignment]
            break

    if matched_role is None:
        return None

    if matched_role in ("operator", "judge") and (
        (matched_role == "operator" and hmac.compare_digest(token, DEFAULT_OPERATOR_TOKEN))
        or (matched_role == "judge" and hmac.compare_digest(token, DEFAULT_JUDGE_TOKEN))
    ):
        if not is_localhost_request(request):
            raise UnauthorizedError(
                "Default dev tokens are refused when not on localhost; set TWINFORGE_OPERATOR_TOKEN and TWINFORGE_JUDGE_TOKEN."
            )

    return matched_role


def _require_authenticated_roles(allowed: tuple[Role, ...]):
    def _dep(request: Request) -> Role:
        auth_present = bool((request.headers.get("Authorization") or "").strip())
        role = resolve_role(request)
        if not auth_present:
            raise UnauthorizedError("Authentication required: provide Authorization Bearer token")
        if role is None:
            raise UnauthorizedError("Invalid or expired bearer token")
        if role not in allowed:
            raise ForbiddenError(f"Role '{role}' is not permitted to access this endpoint")
        return role

    return _dep


require_operator = _require_authenticated_roles(("operator", "judge"))
require_judge = _require_authenticated_roles(("judge",))


async def ws_session(ws: WebSocket) -> tuple[str, EngineService, ConnectionManager]:
    manager: ConnectionManager = ws.app.state.manager
    sessions: Optional[SessionManager] = getattr(ws.app.state, "sessions", None)
    q_params = getattr(ws, "query_params", {}) or {}
    cookies = getattr(ws, "cookies", {}) or {}
    q_sid = sanitize_session_id(q_params.get("session_id"))
    c_sid = sanitize_session_id(cookies.get(SESSION_COOKIE_NAME))
    sid = q_sid or c_sid or "default"
    if sessions is not None:
        sess = await sessions.get_or_create(sid)
        return sid, sess.engine, manager
    return sid, ws.app.state.engine, manager


def ws_engine(ws: WebSocket) -> EngineService:
    return ws.app.state.engine


def ws_manager(ws: WebSocket) -> ConnectionManager:
    return ws.app.state.manager
