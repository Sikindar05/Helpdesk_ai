"""FastAPI application entry point for HelpDesk AI.

Serves both the authenticated API endpoints and the 3-file vanilla frontend
(`index.html`, `style.css`, `script.js`) via FastAPI StaticFiles.
"""

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.helpdesk_agent import HelpdeskOrchestrator
from app.config import get_settings
from app.database.auth import (
    authenticate_and_create_session,
    logout_session,
    resolve_session,
)
from app.database.connection import HelpdeskRepository, PostgresRepository
from app.guardrails.pii_redaction import redact_for_log
from app.mcp_server.tools import (
    AuthorizationError,
    create_ticket_tool,
    get_ticket_by_id_tool,
    list_tickets_tool,
)
from app.rag.ingestion import create_qdrant_client
from app.rag.retriever import PolicyRetriever
from app.voice.speech_to_text import TranscriptionError, transcribe_audio

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class LoginRequest(BaseModel):
    employee_id: str = Field(..., min_length=2, max_length=16)
    passcode: str = Field(..., min_length=1, max_length=128)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)


class TicketCreateRequest(BaseModel):
    category: str = Field(default="General IT", max_length=60)
    priority: str = Field(default="P3", max_length=8)
    subject: str = Field(..., min_length=4, max_length=160)
    description: str = Field(..., min_length=8, max_length=2000)


def _create_app_state() -> tuple[PostgresRepository, Any, PolicyRetriever, HelpdeskOrchestrator]:
    repo = PostgresRepository()
    qdrant_client = None
    try:
        qdrant_client = create_qdrant_client()
    except Exception as exc:
        logger.warning("Qdrant client initialization deferred: %s", type(exc).__name__)
    retriever = PolicyRetriever(client=qdrant_client)
    orchestrator = HelpdeskOrchestrator(repo=repo, retriever=retriever)
    return repo, qdrant_client, retriever, orchestrator


@asynccontextmanager
async def lifespan(app: FastAPI):
    repo, qdrant_client, retriever, orchestrator = _create_app_state()
    app.state.repo = repo
    app.state.qdrant_client = qdrant_client
    app.state.retriever = retriever
    app.state.orchestrator = orchestrator
    yield
    if app.state.qdrant_client is not None:
        try:
            app.state.qdrant_client.close()
        except Exception:
            pass


app = FastAPI(
    title="HelpDesk AI",
    description="Intelligent HR and IT Assistant (Google ADK + RAG + MCP + Groq)",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def get_repo(request: Request) -> HelpdeskRepository:
    return request.app.state.repo


def get_orchestrator(request: Request) -> HelpdeskOrchestrator:
    return request.app.state.orchestrator


def get_retriever(request: Request) -> PolicyRetriever:
    return request.app.state.retriever


def require_authenticated_employee(
    request: Request,
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Resolve authenticated employee strictly from the HttpOnly session cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    employee = resolve_session(repo, raw_token)
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in with a demo employee account to continue.",
        )
    return employee


# ============================================================
# Health Endpoint
# ============================================================
@app.get("/health")
def health_check(
    repo: HelpdeskRepository = Depends(get_repo),
    retriever: PolicyRetriever = Depends(get_retriever),
) -> dict[str, Any]:
    settings = get_settings()
    postgres_ok = repo.ping()
    rag_chunks = 0
    qdrant_ok = False
    try:
        rag_chunks = retriever.count_points()
        qdrant_ok = True
    except Exception as exc:
        logger.warning("Qdrant health check failed: %s", type(exc).__name__)

    overall = "ok" if (postgres_ok and qdrant_ok and settings.has_groq_api_key) else "degraded"
    return {
        "status": overall,
        "app": settings.app_name,
        "postgres": "connected" if postgres_ok else "unavailable",
        "qdrant": "connected" if qdrant_ok else "unavailable",
        "rag_indexed_chunks": rag_chunks,
        "groq_configured": settings.has_groq_api_key,
        "model": settings.groq_model,
        "whisper_model": settings.whisper_model,
    }


# ============================================================
# Demonstration Session Authentication Endpoints
# ============================================================
@app.get("/auth/demo-accounts")
def list_demo_accounts(
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Return non-sensitive synthetic demo account labels for the login screen."""
    try:
        accounts = repo.list_public_demo_accounts()
    except Exception as exc:
        logger.error("Failed to list demo accounts: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable. Start PostgreSQL and try again.",
        ) from exc
    return {
        "is_demo_auth": True,
        "accounts": accounts,
    }


@app.post("/auth/login")
def login(
    payload: LoginRequest,
    response: Response,
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    """Authenticate synthetic employee and issue an HttpOnly opaque session cookie."""
    try:
        result = authenticate_and_create_session(repo, payload.employee_id, payload.passcode)
    except Exception as exc:
        logger.error("Login database error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable because PostgreSQL is offline.",
        ) from exc

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid employee ID or passcode.",
        )

    raw_token, safe_profile = result
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    logger.info("Demo session created for employee=%s", safe_profile["employee_id"])
    return {"employee": safe_profile}


@app.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, str]:
    """Revoke server-side session token and clear the HttpOnly cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    try:
        logout_session(repo, raw_token)
    except Exception as exc:
        logger.warning("Session revocation warning: %s", type(exc).__name__)

    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return {"status": "logged_out"}


@app.get("/auth/me")
def get_me(
    employee: dict[str, Any] = Depends(require_authenticated_employee),
) -> dict[str, Any]:
    """Return the currently authenticated employee profile."""
    return {"employee": employee}


# ============================================================
# Chat & Voice Endpoints (Shared Guarded Pipeline)
# ============================================================
@app.post("/chat")
async def chat(
    payload: ChatRequest,
    employee: dict[str, Any] = Depends(require_authenticated_employee),
    orchestrator: HelpdeskOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    session_id = payload.session_id or f"chat-{uuid.uuid4().hex[:12]}"
    turn = await orchestrator.handle_turn(
        user_text=payload.message,
        employee=employee,
        chat_session_id=session_id,
    )
    return {
        "session_id": session_id,
        "answer": turn.answer,
        "sources": turn.sources,
        "ticket": turn.ticket,
        "status": turn.status,
        "blocked_reason": turn.blocked_reason,
        "insufficient_info": turn.insufficient_info,
        "mcp_tools_called": turn.mcp_tools_called,
    }


@app.post("/voice")
async def voice_chat(
    audio: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    employee: dict[str, Any] = Depends(require_authenticated_employee),
    orchestrator: HelpdeskOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """Transcribe audio with Groq Whisper and run the identical guarded chat pipeline."""
    audio_bytes = await audio.read()
    try:
        transcript = await transcribe_audio(
            audio_bytes=audio_bytes,
            filename=audio.filename,
            content_type=audio.content_type,
        )
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    logger.info(
        "Voice transcript employee=%s text=%s",
        employee["employee_id"],
        redact_for_log(transcript),
    )

    chat_session_id = session_id or f"voice-{uuid.uuid4().hex[:12]}"
    turn = await orchestrator.handle_turn(
        user_text=transcript,
        employee=employee,
        chat_session_id=chat_session_id,
    )
    return {
        "session_id": chat_session_id,
        "transcript": transcript,
        "answer": turn.answer,
        "sources": turn.sources,
        "ticket": turn.ticket,
        "status": turn.status,
        "blocked_reason": turn.blocked_reason,
        "insufficient_info": turn.insufficient_info,
        "mcp_tools_called": turn.mcp_tools_called,
    }


# ============================================================
# Ticket Endpoints (Strictly Employee-Scoped)
# ============================================================
@app.get("/tickets")
def list_tickets(
    employee: dict[str, Any] = Depends(require_authenticated_employee),
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    try:
        return list_tickets_tool(repo, employee["employee_id"])
    except AuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@app.post("/tickets", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    employee: dict[str, Any] = Depends(require_authenticated_employee),
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    result = create_ticket_tool(
        repo=repo,
        authenticated_employee_id=employee["employee_id"],
        category=payload.category,
        priority=payload.priority,
        subject=payload.subject,
        description=payload.description,
    )
    if result.get("status") == "duplicate":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=result.get("message", "Duplicate active ticket already exists."),
        )
    if result.get("status") != "ok":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("message", "Unable to create ticket."),
        )
    return result


@app.get("/tickets/{ticket_id}")
def get_ticket(
    ticket_id: str,
    employee: dict[str, Any] = Depends(require_authenticated_employee),
    repo: HelpdeskRepository = Depends(get_repo),
) -> dict[str, Any]:
    result = get_ticket_by_id_tool(
        repo=repo,
        authenticated_employee_id=employee["employee_id"],
        ticket_id=ticket_id,
    )
    if result.get("status") != "ok":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result.get("message", "Ticket not found."),
        )
    return result


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


# Mount static frontend LAST so API routes always take priority.
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
