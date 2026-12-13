"""CityCare FastAPI entry point."""

import asyncio
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from dotenv import dotenv_values
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Path as ApiPath, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .database import AI_REVIEW_ACTOR, Store, add_follow_up, audit, follow_ups, check_database, configured_database_path, resolve_public_receipt, current_draft, public_reply, get_case, now
from .model_client import ROOT
from .fallback_client import ProviderRouter
from .portal_reports import (
    FAIRNESS_ROWS, OPERATIONS, OPERATIONS_FILES, fairness_report, model_report, operations_report,
)
from .security import (
    CSP_POLICY, MUTATING_ALLOWED_ROLES, RateLimiter, VALID_ROLES,
    check_untrusted_text, client_address, detect_prompt_injection, mask_pii,
)
from .telegram_bot import TelegramBot, telegram_configuration
from .triage import CATALOG, CONTACT, Conflict, GateError, Missing, RoutingRules, input_gate, require
from .workflow import Workflow, elapsed

CaseId = Annotated[str, StringConstraints(pattern=r"^CCG-[0-9]{4}$")]
Language = Literal["english", "hindi", "hinglish"]
Status = Literal["queued", "processing", "manual_review", "awaiting_review", "approved", "rejected", "returned"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
bearer = HTTPBearer(auto_error=False)


class HealthStatus(BaseModel):
    status: Literal["ready", "unavailable"]
    database: Literal["ready", "unavailable"]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PublicGrievance(RequestBody):
    complaint_text: Annotated[str, StringConstraints(min_length=1, max_length=8000)]
    language: Language
    synthetic: Literal[True]


class FollowUp(RequestBody):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    request_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9-]{36}$")]


class ReviewFollowUps(RequestBody):
    through_id: int = Field(ge=1)


class Grievance(PublicGrievance):
    case_id: CaseId
    model: Literal["fast", "reasoning"] = "fast"


class Batch(RequestBody):
    grievances: list[Grievance] = Field(min_length=1, max_length=360)


class OfficerChange(RequestBody):
    expected_version: int = Field(ge=1)
    reason: Reason


class ManualAssessment(OfficerChange):
    classification: dict
    extraction: dict
    sensitivity: dict


class EditDraft(OfficerChange):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class OfficerDecision(OfficerChange):
    decision: Literal["approved", "rejected", "returned"]
    route_revision: int | None = Field(default=None, ge=1)
    draft_revision: int | None = Field(default=None, ge=1)
    draft_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = None


def officer_configuration():
    configured = os.environ.get("CITYCARE_OFFICER_TOKENS")
    if configured is None:
        configured = dotenv_values(ROOT / ".env", interpolate=False).get("CITYCARE_OFFICER_TOKENS")
    if not configured:
        return {}
    try:
        officers = json.loads(configured)
        if not isinstance(officers, dict) or not all(
            re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identity) and isinstance(token, str)
            and re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token) for identity, token in officers.items()
        ) or len(set(officers.values())) != len(officers):
            raise ValueError
        return officers
    except ValueError:
        raise RuntimeError("Invalid CITYCARE_OFFICER_TOKENS configuration") from None


def officer_role_configuration(accounts: dict[str, str]):
    configured = os.environ.get("CITYCARE_OFFICER_ROLES")
    if configured is None:
        configured = dotenv_values(ROOT / ".env", interpolate=False).get("CITYCARE_OFFICER_ROLES")
    roles = {identity: "supervisor" for identity in accounts}
    if not configured:
        return roles
    try:
        parsed = json.loads(configured)
        if not isinstance(parsed, dict) or not all(
            isinstance(identity, str) and isinstance(role, str) and role in VALID_ROLES
            for identity, role in parsed.items()
        ):
            raise ValueError
        for identity, role in parsed.items():
            if identity in roles:
                roles[identity] = role
        return roles
    except ValueError:
        raise RuntimeError("Invalid CITYCARE_OFFICER_ROLES configuration") from None


def export_cell(value):
    if isinstance(value, str) and value.lstrip("\x00\r\n\t ").startswith(("=", "+", "-", "@", "|", "%")):
        return "'" + value
    return value


EXPORTS = {
    "tickets": """SELECT case_id,language,model,status,version,current_queue,urgency,urgency_reason,ward,
                         restricted,processing_ms,failure_code,route_revision,draft_revision,handoff_ready
                  FROM grievances ORDER BY case_id""",
    "routes": """SELECT case_id,revision,issue_id,rule_version,input_json,decision_json
                 FROM route_decisions ORDER BY case_id,revision,issue_id""",
    "stages": """SELECT case_id,stage,gate,code,elapsed_ms,details_json,created_at FROM stages ORDER BY id""",
    "drafts": """SELECT case_id,revision,route_revision,digest,draft_json,actor FROM drafts ORDER BY case_id,revision""",
    "officer-actions": """SELECT case_id,officer_id,action,reason,record_json,created_at
                         FROM officer_actions ORDER BY id""",
    "audit": """SELECT case_id,event,actor,data_json,created_at FROM audit_events ORDER BY id""",
    "fairness": FAIRNESS_ROWS,
}


def create_app(database_path: Path | None = None, *, client_factory=None, officer_tokens=None,
               officer_roles=None, interval_s=5, docs_enabled=True, rate_limit_enabled=True,
               telegram_enabled=True, auto_process_public=False) -> FastAPI:
    database_path = configured_database_path() if database_path is None else database_path
    store = Store(database_path)
    rules = RoutingRules(ROOT / "data" / "routing_rules.csv")
    router = ProviderRouter() if client_factory is None else None
    workflow = Workflow(store, rules, router if router is not None else client_factory, interval_s=interval_s)
    limiter = RateLimiter(enabled=rate_limit_enabled)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store.initialize()
        tokens = officer_configuration() if officer_tokens is None else officer_tokens
        app.state.officer_tokens = tokens
        app.state.officer_roles = officer_role_configuration(tokens) if officer_roles is None else officer_roles
        tg_config = telegram_configuration() if telegram_enabled else None
        app.state.telegram_config = tg_config
        tg_model = (os.environ.get("CITYCARE_TELEGRAM_OPENAI_MODEL") or "gpt-4o-mini").strip()
        tg_workflow = Workflow(
            store, rules,
            ProviderRouter(only_provider="openai", model_override=tg_model) if client_factory is None else client_factory,
            interval_s=1,
        )
        bot = TelegramBot(tg_config, store, tg_workflow) if tg_config else None
        app.state.telegram_bot = bot
        poll_task = asyncio.create_task(bot.poll_forever()) if (bot and tg_config.polling) else None
        try:
            yield
        finally:
            if poll_task:
                poll_task.cancel()
                try:
                    await poll_task
                except asyncio.CancelledError:
                    pass
            if bot:
                await bot.close()

    app = FastAPI(
        title="CityCare Portal", lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if not (docs_enabled and request.url.path in {"/docs", "/redoc", "/openapi.json"}):
            response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def security_log(case_id: str, event: str, data: dict, actor: str | None = None):
        try:
            with store.session(write=True) as db:
                audit(db, case_id, event, data, actor)
        except sqlite3.Error:
            pass

    def enforce_rate_limit(request: Request, bucket: str, *, limit: int, window_s: int,
                           case_id: str = "SECURITY", actor: str | None = None):
        ip = client_address(request)
        retry_after = limiter.check(bucket, ip, limit=limit, window_s=window_s)
        if retry_after is not None:
            security_log(case_id, "rate_limited", {"bucket": bucket, "client_ip": ip, "retry_after_s": retry_after}, actor)
            raise HTTPException(429, detail="rate_limit_exceeded", headers={"Retry-After": str(retry_after)})

    def officer(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
        accounts = request.app.state.officer_tokens
        if not accounts:
            raise HTTPException(503, detail="officer_access_unconfigured")
        if credentials and credentials.credentials.isascii():
            for identity, token in accounts.items():
                if secrets.compare_digest(token, credentials.credentials):
                    return identity
        ip = client_address(request)
        retry_after = limiter.check("auth_failure", ip, limit=15, window_s=60)
        security_log("SECURITY", "auth_failed", {"path": request.url.path, "client_ip": ip})
        if retry_after is not None:
            security_log("SECURITY", "rate_limited", {"bucket": "auth_failure", "client_ip": ip, "retry_after_s": retry_after})
            raise HTTPException(429, detail="rate_limit_exceeded", headers={"Retry-After": str(retry_after)})
        raise HTTPException(401, detail="officer_authentication_required", headers={"WWW-Authenticate": "Bearer"})

    def actor_role(request: Request, identity: str) -> str:
        return request.app.state.officer_roles.get(identity, "supervisor")

    def require_mutating_role(request: Request, identity: str, *, case_id: str = "SECURITY"):
        role = actor_role(request, identity)
        if role not in MUTATING_ALLOWED_ROLES:
            security_log(case_id, "rbac_denied", {"role": role, "path": request.url.path}, identity)
            raise HTTPException(403, detail="insufficient_role_permissions")
        return role

    def require_case_access(request: Request, identity: str, case_id: str):
        role = actor_role(request, identity)
        with store.session() as db:
            row = get_case(db, case_id)
        if row["restricted"] and role not in {"supervisor", "auditor"}:
            security_log(case_id, "rbac_denied", {"role": role, "reason": "restricted_case"}, identity)
            raise HTTPException(403, detail="restricted_case_requires_supervisor")
        return role

    Officer = Annotated[str, Depends(officer)]

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, error):
        safe = [{"location": list(item["loc"]), "type": item["type"]} for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": safe})

    @app.exception_handler(GateError)
    async def gate_error(_request, error):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(Missing)
    async def missing_error(_request, error):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(Conflict)
    async def conflict_error(_request, error):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.exception_handler(sqlite3.Error)
    async def storage_error(_request, _error):
        return JSONResponse(status_code=503, content={"detail": "storage_unavailable"})

    @app.get("/api/health", response_model=HealthStatus)
    def health(response: Response) -> HealthStatus:
        try:
            check_database(database_path)
        except sqlite3.Error:
            response.status_code = 503
            return HealthStatus(status="unavailable", database="unavailable")
        return HealthStatus(status="ready", database="ready")

    @app.get("/api/channels")
    def channels(request: Request):
        tg_config = getattr(request.app.state, "telegram_config", None)
        return {
            "telegram_enabled": bool(tg_config),
            "telegram_bot_url": f"https://t.me/{tg_config.username}" if (tg_config and tg_config.username) else None,
        }

    @app.post("/api/telegram/webhook")
    async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None):
        enforce_rate_limit(request, "tg_webhook", limit=60, window_s=60)
        bot = getattr(request.app.state, "telegram_bot", None)
        tg_config = getattr(request.app.state, "telegram_config", None)
        if not bot or not tg_config:
            raise HTTPException(404, detail="telegram_bot_unconfigured")
        if not tg_config.webhook_secret:
            raise HTTPException(503, detail="webhook_secret_unconfigured")
        if not secrets.compare_digest(tg_config.webhook_secret, x_telegram_bot_api_secret_token or ""):
            security_log("SECURITY", "auth_failed", {"path": request.url.path, "client_ip": client_address(request)})
            raise HTTPException(403, detail="invalid_webhook_secret")
        payload = await request.json()
        if isinstance(payload, dict):
            await bot.handle_update(payload)
        return {"ok": True}

    def intake(payload, actor):
        data = payload.model_dump(exclude={"synthetic"})
        started = time.monotonic()
        try:
            input_gate({"case_id": data["case_id"], "complaint_text": data["complaint_text"]})
        except GateError as error:
            with store.session(write=True) as db:
                audit(db, data["case_id"], "intake_held",
                      {"code": str(error), "preview": mask_pii(data["complaint_text"][:120])}, actor)
            raise
        if cues := detect_prompt_injection(data["complaint_text"]):
            security_log(data["case_id"], "prompt_injection_suspected", {"patterns": cues}, actor)
        return data | {"intake_ms": elapsed(started)}

    @app.post("/api/public/grievances", status_code=201)
    def submit_public(payload: PublicGrievance, request: Request, response: Response, background_tasks: BackgroundTasks):
        enforce_rate_limit(request, "public_submit", limit=20, window_s=60)
        started = time.monotonic()
        try:
            input_gate({"case_id": "CCG-4000", "complaint_text": payload.complaint_text})
        except GateError as error:
            security_log("SECURITY", "unsafe_input_blocked",
                         {"channel": "public_portal", "code": str(error), "client_ip": client_address(request)})
            raise
        cues = detect_prompt_injection(payload.complaint_text)
        tracking_key = secrets.token_urlsafe(24)
        with store.session(write=True) as db:
            used = {row[0] for row in db.execute(
                "SELECT case_id FROM grievances WHERE case_id BETWEEN 'CCG-4000' AND 'CCG-8999'")}
            case_id = next((case for n in range(4000, 9000) if (case := f"CCG-{n}") not in used), None)
            if case_id is None:
                raise HTTPException(503, detail="prototype_intake_full")
            stamp = now()
            db.execute("""INSERT INTO grievances(case_id,complaint_text,language,model,created_at,updated_at)
                          VALUES (?,?,?,'fast',?,?)""",
                       (case_id, payload.complaint_text, payload.language, stamp, stamp))
            db.execute("INSERT INTO public_receipts VALUES (?,?)",
                       (case_id, hashlib.sha256(tracking_key.encode()).hexdigest()))
            store._stage(db, case_id, "input_validation", "passed", "ok", elapsed(started), {})
            audit(db, case_id, "registered", {"synthetic": True, "channel": "public_portal"})
            if cues:
                audit(db, case_id, "prompt_injection_suspected", {"patterns": cues, "channel": "public_portal"})
        if auto_process_public:
            background_tasks.add_task(workflow.process, case_id, "public-portal")
        response.headers["Cache-Control"] = "no-store"
        return {"case_id": case_id, "tracking_key": tracking_key, "status": "queued"}

    def validate_follow_up(message):
        if issue := check_untrusted_text(message):
            raise GateError(issue)
        require(not CONTACT.search(message), "possible_personal_data")

    def public_ticket(db, case_id):
        row = get_case(db, case_id)
        ticket = {key: row[key] for key in ("case_id", "status", "language", "created_at", "updated_at")}
        ticket["follow_ups"] = follow_ups(db, case_id)
        if row["status"] == "approved":
            draft = current_draft(db, row)
            if draft and draft["route_revision"] == row["route_revision"]:
                ticket["approved_reply"] = public_reply(draft)
        return ticket

    @app.post("/api/public/grievances/{case_id}/follow-ups", status_code=201)
    def add_resident_follow_up(case_id: CaseId, payload: FollowUp, request: Request, response: Response,
                               x_tracking_key: Annotated[str | None, Header()] = None):
        enforce_rate_limit(request, "public_follow_up", limit=15, window_s=60, case_id=case_id)
        with store.session(write=True) as db:
            resolved_id = resolve_public_receipt(db, case_id, x_tracking_key)
            if resolved_id is None:
                raise Missing("tracking_receipt_not_found")
            validate_follow_up(payload.message)
            add_follow_up(db, resolved_id, "resident", payload.message, payload.request_id)
            response.headers["Cache-Control"] = "no-store"
            return public_ticket(db, resolved_id)

    @app.get("/api/public/grievances/{case_id}")
    def track_public(case_id: CaseId, request: Request, response: Response,
                     x_tracking_key: Annotated[str | None, Header()] = None):
        enforce_rate_limit(request, "public_track", limit=30, window_s=60, case_id=case_id)
        with store.session() as db:
            resolved_id = resolve_public_receipt(db, case_id, x_tracking_key)
            if resolved_id is None:
                security_log(case_id, "public_track_failed", {"client_ip": client_address(request)})
                raise Missing("tracking_receipt_not_found")
            ticket = public_ticket(db, resolved_id)
        response.headers["Cache-Control"] = "no-store"
        return ticket

    @app.get("/api/session")
    def session(request: Request, actor: Officer):
        return {"officer_id": actor, "role": actor_role(request, actor)}

    @app.post("/api/grievances", status_code=201)
    async def register(payload: Grievance, request: Request, actor: Officer, process: bool = True):
        require_mutating_role(request, actor, case_id=payload.case_id)
        case = intake(payload, actor)
        store.add([case], actor)
        if process and store.ticket(payload.case_id)["status"] == "queued":
            try:
                await workflow.process(payload.case_id, actor)
            except Conflict:
                pass  # A simultaneous submission already claimed this exact case.
        return store.ticket(payload.case_id)

    @app.post("/api/grievances/{case_id}/process")
    async def process_ticket(case_id: CaseId, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        await workflow.process(case_id, actor)
        return store.ticket(case_id)

    @app.post("/api/grievances/{case_id}/retry-draft")
    async def retry_draft(case_id: CaseId, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        await workflow.process(case_id, actor, retry_draft=True)
        return store.ticket(case_id)

    @app.get("/api/grievances")
    def list_tickets(actor: Officer, request: Request, response: Response, status: Status | None = None,
                     language: Language | None = None,
                     urgency: Literal["low", "medium", "high", "critical"] | None = None,
                     search: Annotated[str, Query(max_length=100)] = "",
                     follow_up_pending: bool = False,
                     offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=200)] = 50):
        can_view_restricted = actor_role(request, actor) in {"supervisor", "auditor"}
        pending_count = """(SELECT COUNT(*) FROM follow_up_messages f
            WHERE f.case_id=grievances.case_id AND f.sender='resident' AND f.reviewed_at IS NULL)"""
        filters = f"""WHERE (? IS NULL OR status=?) AND (? IS NULL OR language=?)
                     AND (? IS NULL OR urgency=?)
                     AND (instr(lower(case_id),?) OR instr(lower(COALESCE(current_queue,'')),?)
                          OR ((restricted=0 OR ?) AND instr(lower(complaint_text),?)))
                     AND (NOT ? OR ((restricted=0 OR ?) AND {pending_count}>0))"""
        term = search.strip().lower()
        args = (status, status, language, language, urgency, urgency, term, term, can_view_restricted,
                term, follow_up_pending, can_view_restricted)
        with store.session() as db:
            response.headers["X-Total-Count"] = str(db.execute(
                "SELECT COUNT(*) FROM grievances " + filters, args).fetchone()[0])
            return [dict(row) for row in db.execute(f"""
                SELECT case_id,language,model,status,version,updated_at,current_queue,urgency,ward,restricted,
                       CASE WHEN restricted=0 OR ? THEN {pending_count} ELSE 0 END AS pending_follow_ups
                FROM grievances
            """ + filters + " ORDER BY updated_at DESC,case_id LIMIT ? OFFSET ?",
                       (can_view_restricted, *args, limit, offset))]

    @app.get("/api/grievances/{case_id}")
    def track(case_id: CaseId, request: Request, actor: Officer):
        require_case_access(request, actor, case_id)
        return store.ticket(case_id)

    @app.post("/api/grievances/{case_id}/follow-ups", status_code=201)
    def send_officer_follow_up(case_id: CaseId, payload: FollowUp, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        validate_follow_up(payload.message)
        with store.session(write=True) as db:
            if not db.execute("SELECT 1 FROM public_receipts WHERE case_id=?", (case_id,)).fetchone():
                raise Conflict("public_receipt_required")
            if get_case(db, case_id)["restricted"] and actor_role(request, actor) != "supervisor":
                raise HTTPException(403, detail="restricted_case_requires_supervisor")
            add_follow_up(db, case_id, "officer", payload.message, payload.request_id, actor)
        return store.ticket(case_id)

    @app.post("/api/grievances/{case_id}/follow-ups/review")
    def review_resident_follow_ups(case_id: CaseId, payload: ReviewFollowUps, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        with store.session(write=True) as db:
            if get_case(db, case_id)["restricted"] and actor_role(request, actor) != "supervisor":
                raise HTTPException(403, detail="restricted_case_requires_supervisor")
            changes = db.execute("""
                UPDATE follow_up_messages SET reviewed_at=?
                WHERE case_id=? AND sender='resident' AND reviewed_at IS NULL AND id<=?
            """, (now(), case_id, payload.through_id)).rowcount
            if changes:
                audit(db, case_id, "follow_ups_reviewed", {"count": changes}, actor)
        return store.ticket(case_id)

    @app.post("/api/batches", status_code=201)
    def register_batch(payload: Batch, request: Request, actor: Officer):
        require_mutating_role(request, actor)
        ids = [item.case_id for item in payload.grievances]
        require(len(set(ids)) == len(ids), "duplicate_batch_case_ids")
        return store.batch_info(store.add([intake(item, actor) for item in payload.grievances], actor, batch=True))

    @app.get("/api/batches")
    def list_batches(_actor: Officer):
        with store.session() as db:
            return [dict(row) for row in db.execute("""
                SELECT b.batch_id,b.created_at,COUNT(m.case_id) AS total,
                       SUM(g.status='queued') AS queued
                FROM batches b JOIN batch_members m USING(batch_id)
                JOIN grievances g USING(case_id) GROUP BY b.batch_id ORDER BY b.created_at DESC
            """)]

    @app.get("/api/batches/{batch_id}")
    def batch_status(batch_id: Annotated[str, ApiPath(pattern=r"^[a-f0-9]{32}$")], _actor: Officer):
        return store.batch_info(batch_id)

    @app.post("/api/batches/{batch_id}/process")
    async def process_batch(batch_id: Annotated[str, ApiPath(pattern=r"^[a-f0-9]{32}$")], request: Request, actor: Officer,
                            limit: Annotated[int, Query(ge=1, le=20)] = 3,
                            use_fallback_during_gemini_pause: bool = False):
        require_mutating_role(request, actor)
        snapshot = store.batch_info(batch_id)
        if snapshot["pause_until"] and snapshot["pause_until"] > time.time():
            if not use_fallback_during_gemini_pause or router is None:
                return snapshot
            router.defer_gemini(snapshot["pause_until"] - time.time())
            if not router.fallback_ready():
                return snapshot
            # The checkpoint predates failover. Keep Gemini deferred and allow another provider.
            workflow.quota_until = 0.0
        queued = [row["case_id"] for row in snapshot["cases"] if row["status"] == "queued"]
        for case_id in queued[:limit]:
            try:
                wait = await workflow.process(case_id, actor)
            except Conflict:
                continue
            if wait:
                with store.session(write=True) as db:
                    db.execute("UPDATE batches SET pause_until=MAX(COALESCE(pause_until,0),?) WHERE batch_id=?",
                               (time.time() + wait, batch_id))
                break
            if store.ticket(case_id)["failure_code"] in {"model_configuration", "http_401", "http_403", "http_402"}:
                break
        return store.batch_info(batch_id)

    @app.put("/api/grievances/{case_id}/assessment")
    def assess(case_id: CaseId, payload: ManualAssessment, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        if issue := check_untrusted_text(payload.reason):
            raise GateError(issue)
        require(not CONTACT.search(payload.reason), "possible_personal_data")
        workflow.manual_assessment(case_id, payload, actor)
        return store.ticket(case_id)

    @app.put("/api/grievances/{case_id}/draft")
    def edit(case_id: CaseId, payload: EditDraft, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        if issue := check_untrusted_text(payload.reason) or check_untrusted_text(payload.message):
            raise GateError(issue)
        require(not CONTACT.search(payload.reason), "possible_personal_data")
        workflow.edit(case_id, payload, actor)
        return store.ticket(case_id)

    @app.post("/api/grievances/{case_id}/decision")
    def decide(case_id: CaseId, payload: OfficerDecision, request: Request, actor: Officer):
        require_mutating_role(request, actor, case_id=case_id)
        require_case_access(request, actor, case_id)
        if issue := check_untrusted_text(payload.reason):
            raise GateError(issue)
        require(not CONTACT.search(payload.reason), "possible_personal_data")
        workflow.decide(case_id, payload, actor)
        return store.ticket(case_id)

    @app.get("/api/security/audit")
    def security_audit(request: Request, actor: Officer,
                       limit: Annotated[int, Query(ge=1, le=200)] = 50):
        role = actor_role(request, actor)
        if role not in {"supervisor", "auditor"}:
            security_log("SECURITY", "rbac_denied", {"role": role, "path": request.url.path}, actor)
            raise HTTPException(403, detail="insufficient_role_permissions")
        with store.session() as db:
            return [{"case_id": row["case_id"], "event": row["event"], "actor": row["actor"],
                     "created_at": row["created_at"], "data": json.loads(row["data_json"])}
                    for row in db.execute(
                        """SELECT case_id,event,actor,data_json,created_at FROM audit_events
                           WHERE case_id='SECURITY' OR event IN (
                             'auth_failed','rate_limited','public_track_failed','rbac_denied',
                             'prompt_injection_suspected','unsafe_input_blocked','intake_held'
                           ) ORDER BY id DESC LIMIT ?""", (limit,))]

    @app.get("/api/grievances/{case_id}/audit")
    def case_audit(case_id: CaseId, request: Request, actor: Officer):
        require_case_access(request, actor, case_id)
        with store.session() as db:
            get_case(db, case_id)
            return [{"event": row["event"], "actor": row["actor"], "created_at": row["created_at"],
                     "data": json.loads(row["data_json"])} for row in db.execute(
                "SELECT event,actor,data_json,created_at FROM audit_events WHERE case_id=? ORDER BY id", (case_id,))]

    @app.get("/api/officer/prepared-replies")
    def prepared_replies(request: Request, actor: Officer):
        can_view_restricted = actor_role(request, actor) in {"supervisor", "auditor"}
        with store.session() as db:
            rows = db.execute("""
                SELECT g.case_id,g.version,g.complaint_text,g.urgency,g.urgency_reason,g.ward,
                       g.current_queue,g.restricted,d.revision AS draft_revision,d.route_revision,
                       d.digest AS draft_sha256,d.draft_json,
                       (SELECT json_extract(r.decision_json,'$.proposed_department')
                        FROM route_decisions r WHERE r.case_id=g.case_id AND r.revision=g.route_revision
                        ORDER BY r.issue_id LIMIT 1) AS department
                FROM grievances g JOIN drafts d
                  ON g.case_id=d.case_id AND g.draft_revision=d.revision AND g.route_revision=d.route_revision
                WHERE g.status='awaiting_review' AND d.actor=? AND (g.restricted=0 OR ?)
                  AND NOT EXISTS (
                      SELECT 1 FROM follow_up_messages f WHERE f.case_id=g.case_id
                        AND f.sender='resident' AND f.reviewed_at IS NULL
                  )
                ORDER BY g.priority_alert DESC, g.case_id
            """, (AI_REVIEW_ACTOR, can_view_restricted))
            replies = []
            for row in rows:
                reply = dict(row)
                reply["draft"] = json.loads(reply.pop("draft_json"))
                replies.append(reply)
            return replies

    @app.get("/api/analytics")
    def analytics(_actor: Officer):
        with store.session() as db:
            rollup = {}
            for field in ("status", "urgency", "language", "ward"):
                rollup[field] = dict(db.execute(f"""
                    SELECT COALESCE({field},'unknown'),COUNT(*) FROM grievances GROUP BY {field}
                """))
            routes = dict(db.execute("""
                SELECT json_extract(r.decision_json,'$.proposed_department'), COUNT(*)
                FROM route_decisions r JOIN grievances g USING(case_id)
                WHERE r.revision=g.route_revision GROUP BY 1
            """))
            issue_urgency = [dict(row) for row in db.execute("""
                SELECT json_extract(r.input_json,'$.category_code') AS category,
                       json_extract(r.input_json,'$.urgency') AS urgency, COUNT(*) AS count
                FROM route_decisions r JOIN grievances g USING(case_id)
                WHERE r.revision=g.route_revision GROUP BY 1,2 ORDER BY 1,2
            """)]
            total, average = db.execute("SELECT COUNT(*),AVG(processing_ms) FROM grievances").fetchone()
            return {"total": total, "average_processing_ms": average, "counts": rollup,
                    "issue_routes": routes, "provisional_issue_urgency": issue_urgency}

    @app.get("/api/routing-catalog")
    def routing_catalog(_actor: Officer):
        return {"categories": [{"code": row["category_code"], "name": row["category_name"]}
                               for row in rules.rows.values()],
                "sensitivity_codes": CATALOG["$defs"]["sensitivity_code"]["enum"]}

    @app.get("/api/analytics/evaluation")
    def evaluation_analytics(_actor: Officer):
        try:
            return operations_report()
        except FileNotFoundError:
            raise HTTPException(503, "evaluation_report_unavailable") from None

    @app.get("/api/analytics/evaluation/files/{filename}")
    def evaluation_file(filename: str, _actor: Officer):
        if filename not in OPERATIONS_FILES or not (OPERATIONS / filename).is_file():
            raise HTTPException(404, "evaluation_file_not_found")
        csv_file = filename.endswith(".csv")
        return FileResponse(
            OPERATIONS / filename, media_type="text/csv" if csv_file else "image/png",
            filename=filename, content_disposition_type="attachment" if csv_file else "inline",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/fairness")
    def fairness(request: Request, actor: Officer):
        with store.session() as db:
            return fairness_report(db, include_restricted=actor_role(request, actor) in {"supervisor", "auditor"})

    @app.get("/api/model-comparison")
    def comparison(_actor: Officer):
        return model_report()

    @app.get("/api/decision-log")
    def decisions(actor: Officer, request: Request, response: Response, search: Annotated[str, Query(max_length=100)] = "",
                  action: Literal["assess", "edit", "approved", "rejected", "returned"] | None = None,
                  offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=200)] = 50):
        condition = """WHERE (? IS NULL OR action=?) AND
                     (instr(lower(case_id),?) OR instr(lower(officer_id),?) OR instr(lower(reason),?))
                     AND (? OR NOT EXISTS (
                         SELECT 1 FROM grievances g WHERE g.case_id=officer_actions.case_id AND g.restricted=1
                     ))"""
        term = search.strip().lower()
        args = (action, action, term, term, term, actor_role(request, actor) in {"supervisor", "auditor"})
        with store.session() as db:
            response.headers["X-Total-Count"] = str(db.execute(
                "SELECT COUNT(*) FROM officer_actions " + condition, args).fetchone()[0])
            return [dict(row) for row in db.execute("""
                SELECT id,case_id,officer_id,action,reason,created_at FROM officer_actions
            """ + condition + " ORDER BY id DESC LIMIT ? OFFSET ?", (*args, limit, offset))]

    @app.get("/api/exports/model-checks.csv")
    def export_model_checks(_actor: Officer):
        rows = model_report()["checks"]
        output = io.StringIO(newline="")
        if rows:
            writer = csv.DictWriter(output, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows({key: export_cell(value) for key, value in row.items()} for row in rows)
        return Response(output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="citycare-model-checks.csv"',
                                 "Cache-Control": "no-store"})

    @app.get("/api/exports/{kind}.csv")
    def export(kind: Literal["tickets", "routes", "stages", "drafts", "officer-actions", "audit", "fairness"],
               request: Request, actor: Officer):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        with store.session() as db:
            query = EXPORTS[kind]
            if actor_role(request, actor) == "officer":
                query = f"""SELECT visible.* FROM ({query}) visible WHERE visible.case_id<>'SECURITY'
                    AND NOT EXISTS (SELECT 1 FROM grievances g WHERE g.case_id=visible.case_id AND g.restricted=1)"""
            records = db.execute(query)
            writer.writerow([column[0] for column in records.description])
            writer.writerows([export_cell(value) for value in row] for row in records)
        return Response(output.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="citycare-{kind}.csv"',
                                 "Cache-Control": "no-store"})

    return app


app = create_app()
