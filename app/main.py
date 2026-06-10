from __future__ import annotations

from datetime import UTC, datetime
from time import perf_counter

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.frontend import FRONTEND_DIR, index_response
from app.guardrails import GuardrailEngine
from app.monitoring import GatewayStore
from app.providers import ProviderRegistry
from app.schemas import (
    CanvasRequest,
    CanvasResponse,
    ChatRequest,
    ChatResponse,
    GroupChatRequest,
    GroupChatResponse,
    GuardrailReport,
    GuardrailViolation,
    HealthResponse,
    OverviewResponse,
    PoliciesResponse,
    ProvidersResponse,
    RecentRequest,
    RequestsResponse,
    StudioRequest,
    StudioResponse,
    WorkbenchRequest,
)
from app.workbench import build_canvas_response, build_group_chat_response, build_studio_response

app = FastAPI(title="LLM Guardrails Gateway-First", version=settings.app_version)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

guardrail_engine = GuardrailEngine()
provider_registry = ProviderRegistry()
gateway_store = GatewayStore(history_limit=settings.request_history_limit)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return index_response()


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", gateway=settings.gateway_name, version=settings.app_version)


@app.get("/api/overview", response_model=OverviewResponse)
async def overview() -> OverviewResponse:
    return gateway_store.get_overview(
        gateway_name=settings.gateway_name,
        environment=settings.environment,
        provider_count=len(provider_registry.list()),
        policy_profiles=len(guardrail_engine.policy_profiles()),
    )


@app.get("/api/providers", response_model=ProvidersResponse)
async def providers() -> ProvidersResponse:
    return ProvidersResponse(providers=provider_registry.list())


@app.get("/api/policies", response_model=PoliciesResponse)
async def policies() -> PoliciesResponse:
    return PoliciesResponse(profiles=guardrail_engine.policy_profiles())


@app.get("/api/requests", response_model=RequestsResponse)
async def recent_requests(limit: int = Query(default=12, ge=1, le=30)) -> RequestsResponse:
    return RequestsResponse(items=gateway_store.get_recent_requests(limit))


@app.post("/v1/gateway/chat", response_model=ChatResponse)
async def gateway_chat(request: ChatRequest) -> ChatResponse:
    return await _execute_chat_request(request)


@app.post("/api/workbench/chat", response_model=ChatResponse)
async def workbench_chat(request: WorkbenchRequest) -> ChatResponse:
    return await _execute_chat_request(_build_chat_request(request, channel="workspace-chat"))


@app.post("/api/workbench/studio", response_model=StudioResponse)
async def workbench_studio(request: StudioRequest) -> StudioResponse:
    gateway_response = await _execute_chat_request(
        _build_chat_request(
            request,
            channel=f"{request.mode}-studio",
            prompt_override=f"Prepare a professional {request.mode} direction for this request: {request.prompt}",
        )
    )
    return build_studio_response(request, gateway_response)


@app.post("/api/workbench/group-chat", response_model=GroupChatResponse)
async def workbench_group_chat(request: GroupChatRequest) -> GroupChatResponse:
    gateway_response = await _execute_chat_request(
        _build_chat_request(
            request,
            channel="group-chat",
            prompt_override=f"Facilitate a multi-model discussion for this prompt: {request.prompt}",
        )
    )
    return build_group_chat_response(request, gateway_response)


@app.post("/api/workbench/canvas", response_model=CanvasResponse)
async def workbench_canvas(request: CanvasRequest) -> CanvasResponse:
    gateway_response = await _execute_chat_request(
        _build_chat_request(
            request,
            channel="canvas-builder",
            prompt_override=f"Draft a UI canvas spec for this request: {request.prompt}",
        )
    )
    return build_canvas_response(request, gateway_response)


async def _execute_chat_request(request: ChatRequest) -> ChatResponse:
    started_at = perf_counter()
    actor = request.user_id or request.tenant_id or "anonymous"
    rate_limit = gateway_store.allow_request(actor=actor, limit=settings.rate_limit_per_minute, window_seconds=60)

    if not rate_limit.allowed:
        report = GuardrailReport(
            allowed=False,
            risk_score=1.0,
            summary="The request was blocked because the actor exceeded the configured rate limit.",
            recommended_action="block",
            violations=[
                GuardrailViolation(
                    name="rate_limit_exceeded",
                    category="traffic-control",
                    description=f"Rate limit exceeded. Retry after {rate_limit.retry_after_seconds} seconds.",
                    severity="high",
                    action="block",
                )
            ],
            applied_policies=["traffic-control", "tenant-aware-throttling"],
            trace_id=request.trace_id,
        )
        _record_request(
            request=request,
            provider_name=request.provider or settings.default_provider,
            status="blocked",
            output="",
            report=report,
            latency_ms=_elapsed_ms(started_at),
        )
        raise HTTPException(
            status_code=429,
            detail={
                "message": "Request blocked by gateway rate limiting.",
                "guardrail_report": report.model_dump(),
            },
        )

    input_report = guardrail_engine.validate_request(request)
    if not input_report.allowed:
        _record_request(
            request=request,
            provider_name=request.provider or settings.default_provider,
            status="blocked",
            output="",
            report=input_report,
            latency_ms=_elapsed_ms(started_at),
        )
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Request blocked by gateway guardrails.",
                "guardrail_report": input_report.model_dump(),
            },
        )

    provider_name = request.provider or settings.default_provider

    try:
        provider = provider_registry.get(provider_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw_output = await provider.generate(request)
    safe_output, output_report = guardrail_engine.filter_output(raw_output, request.trace_id)
    final_report = guardrail_engine.merge_reports(input_report, output_report)
    latency_ms = _elapsed_ms(started_at)
    status = _response_status(final_report)

    response = ChatResponse(
        model=request.model,
        provider=provider_name,
        status=status,
        output=safe_output,
        request_id=request.trace_id,
        created_at=_timestamp(),
        latency_ms=latency_ms,
        guardrail_report=final_report,
    )
    _record_request(
        request=request,
        provider_name=provider_name,
        status=status,
        output=safe_output,
        report=final_report,
        latency_ms=latency_ms,
    )
    return response


def _build_chat_request(
    request: WorkbenchRequest,
    *,
    channel: str,
    prompt_override: str | None = None,
) -> ChatRequest:
    metadata = {**request.metadata, "channel": channel}
    return ChatRequest(
        model=request.model,
        provider=request.provider,
        messages=[{"role": "user", "content": prompt_override or request.prompt}],
        policy_profile=request.policy_profile,
        metadata=metadata,
        user_id=request.user_id,
        tenant_id=request.tenant_id,
    )


def _response_status(report: GuardrailReport) -> str:
    if report.redactions:
        return "sanitized"
    if report.recommended_action == "review":
        return "review"
    return "allowed"


def _timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _elapsed_ms(started_at: float) -> int:
    return int((perf_counter() - started_at) * 1000)


def _record_request(
    request: ChatRequest,
    provider_name: str,
    status: str,
    output: str,
    report: GuardrailReport,
    latency_ms: int,
) -> None:
    gateway_store.record_request(
        RecentRequest(
            trace_id=request.trace_id,
            created_at=_timestamp(),
            provider=provider_name,
            policy_profile=request.policy_profile,
            status=status,  # type: ignore[arg-type]
            risk_score=report.risk_score,
            latency_ms=latency_ms,
            user_preview=_compact_preview(next((m.content for m in request.messages if m.role == "user"), "")),
            output_preview=_compact_preview(output),
            violation_names=[violation.name for violation in report.violations],
        )
    )


def _compact_preview(value: str, limit: int = 110) -> str:
    value = " ".join(value.split())
    if len(value) <= limit:
        return value
    return f"{value[:limit - 3]}..."
