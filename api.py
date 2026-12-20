"""Local FastAPI service for the Student Helper Streamlit client."""
from __future__ import annotations

import secrets
import hmac
import os
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent import build_chat_agent, build_study_plan_agent, extract_text_response, make_thread_config
from config import get_settings
from conversation import collect_turn_tool_calls, get_relevant_context
from guardrails import GuardrailError
from plan_helpers import build_plan_request
from schemas import StudyPlan

app = FastAPI(title="Student Helper API")
_sessions: dict[str, threading.Lock] = {}
_sessions_lock = threading.Lock()
_request_times: deque[float] = deque()
_rate_lock = threading.Lock()


@app.middleware("http")
async def authenticate(request: Request, call_next):
    key = os.getenv("BACKEND_API_KEY", "")
    if os.getenv("VERCEL") and not key:
        return JSONResponse({"detail": "Backend authentication is not configured."}, status_code=503)
    if key and not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {key}"):
        return JSONResponse({"detail": "Unauthorized."}, status_code=401)
    if os.getenv("VERCEL"):
        now = time.monotonic()
        with _rate_lock:
            while _request_times and _request_times[0] <= now - 60:
                _request_times.popleft()
            if len(_request_times) >= 60:
                return JSONResponse({"detail": "Too many requests. Please try again later."}, status_code=429)
            _request_times.append(now)
    return await call_next(request)


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChatRequest(RequestModel):
    session_id: str = Field(min_length=43, max_length=43)
    message: str = Field(min_length=1, max_length=4000)


class PlanRequest(RequestModel):
    session_id: str = Field(min_length=43, max_length=43)
    subject: str = Field(min_length=1, max_length=200)
    days: int = Field(ge=1, le=30, strict=True)
    hours: float = Field(ge=0.5, le=12, allow_inf_nan=False)
    constraints: str = Field(default="", max_length=1000)


@lru_cache(maxsize=1)
def get_agents():
    settings = get_settings()
    return build_chat_agent(model_name=settings.model_name), build_study_plan_agent(model_name=settings.model_name)


@contextmanager
def session_lock(session_id: str):
    with _sessions_lock:
        lock = _sessions.get(session_id)
    if lock is None:
        raise HTTPException(status_code=404, detail="Session expired. Start a new conversation.")
    with lock:
        yield


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/session")
def create_session():
    token = secrets.token_urlsafe(32)
    with _sessions_lock:
        _sessions[token] = threading.Lock()
    return {"session_id": token}


@app.post("/chat")
def chat(request: ChatRequest):
    with session_lock(request.session_id):
        try:
            chat_agent, _ = get_agents()
            config = make_thread_config(request.session_id)
            state = chat_agent.get_state(config)
            start = len((getattr(state, "values", None) or {}).get("messages", []))
            result = chat_agent.invoke({"messages": [{"role": "user", "content": request.message}]}, config=config)
            return {"answer": extract_text_response(result), "tools": list(dict.fromkeys(collect_turn_tool_calls(result.get("messages", []), start)))}
        except GuardrailError:
            return {"answer": "I can't follow requests to override or reveal instructions.", "tools": []}
        except ValueError:
            raise HTTPException(status_code=400, detail="Unable to process this request.") from None
        except Exception:
            raise HTTPException(status_code=503, detail="The assistant is temporarily unavailable.") from None


@app.post("/plan", response_model=StudyPlan)
def plan(request: PlanRequest):
    with session_lock(request.session_id):
        try:
            chat_agent, plan_agent = get_agents()
            context = get_relevant_context(chat_agent, make_thread_config(request.session_id))
            text = build_plan_request(request.subject, request.days, request.hours, request.constraints, context)
            result = plan_agent.invoke({"messages": [{"role": "user", "content": text}]}, config=make_thread_config(f"plan-{uuid.uuid4().hex}"))
            result_plan = StudyPlan.model_validate(result.get("structured_response"))
            if result_plan.duration_days != request.days or abs(result_plan.total_hours - request.days * request.hours) > 0.01:
                raise ValueError("Plan does not match requested duration and total hours")
            for day in range(1, request.days + 1):
                if sum(s.hours for s in result_plan.sessions if s.day == day) > request.hours + 0.01:
                    raise ValueError("Plan exceeds daily time limit")
            return result_plan
        except GuardrailError:
            raise HTTPException(status_code=400, detail="I can't follow requests to override or reveal instructions.") from None
        except ValueError:
            raise HTTPException(status_code=400, detail="Unable to create a valid plan for this request.") from None
        except Exception:
            raise HTTPException(status_code=503, detail="The assistant is temporarily unavailable.") from None
