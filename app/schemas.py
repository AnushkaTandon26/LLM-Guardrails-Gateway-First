from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


MessageRole = Literal["system", "user", "assistant"]
Severity = Literal["low", "medium", "high"]
Action = Literal["allow", "redact", "review", "block"]
GatewayStatus = Literal["allowed", "blocked", "review", "sanitized"]
PolicyProfileName = Literal["balanced", "strict", "internal"]
StudioMode = Literal["image", "video"]


class ChatMessage(BaseModel):
    role: MessageRole
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    model: str = "mock-guarded-chat"
    provider: str | None = None
    messages: list[ChatMessage] = Field(min_length=1)
    policy_context: list[str] = Field(default_factory=list)
    policy_profile: PolicyProfileName = "balanced"
    metadata: dict[str, str] = Field(default_factory=dict)
    user_id: str | None = None
    tenant_id: str = "demo-workspace"
    session_id: str | None = None
    trace_id: str = Field(default_factory=lambda: str(uuid4()))

    @field_validator("messages")
    @classmethod
    def ensure_user_message_present(cls, messages: list[ChatMessage]) -> list[ChatMessage]:
        if not any(message.role == "user" for message in messages):
            raise ValueError("At least one user message is required.")
        return messages


class GuardrailViolation(BaseModel):
    name: str
    category: str
    description: str
    severity: Severity
    action: Action


class GuardrailReport(BaseModel):
    allowed: bool
    risk_score: float
    summary: str
    recommended_action: Action
    violations: list[GuardrailViolation]
    applied_policies: list[str]
    redactions: list[str] = Field(default_factory=list)
    trace_id: str


class ChatResponse(BaseModel):
    model: str
    provider: str
    status: GatewayStatus
    output: str
    request_id: str
    created_at: str
    latency_ms: int
    guardrail_report: GuardrailReport


class WorkbenchRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    provider: str | None = None
    policy_profile: PolicyProfileName = "balanced"
    metadata: dict[str, str] = Field(default_factory=dict)
    user_id: str | None = None
    tenant_id: str = "demo-workspace"
    model: str = "mock-guarded-chat"


class StudioRequest(WorkbenchRequest):
    mode: StudioMode
    aspect_ratio: str | None = None
    quality: str | None = None
    variations: int | None = Field(default=None, ge=1, le=4)
    duration: str | None = None


class StudioResponse(BaseModel):
    mode: StudioMode
    title: str
    creative_brief: str
    prompt_package: list[str]
    production_notes: list[str]
    safety_notes: list[str]
    gateway_response: ChatResponse


class GroupChatRequest(WorkbenchRequest):
    models: list[str] = Field(min_length=2, max_length=5)


class GroupChatTurn(BaseModel):
    speaker: str
    focus: str
    message: str


class GroupChatResponse(BaseModel):
    turns: list[GroupChatTurn]
    synthesis: str
    gateway_response: ChatResponse


class CanvasRequest(WorkbenchRequest):
    theme: str | None = None


class CanvasResponse(BaseModel):
    title: str
    summary: str
    json_spec: dict[str, Any]
    gateway_response: ChatResponse


class HealthResponse(BaseModel):
    status: str
    gateway: str
    version: str


class MetricCard(BaseModel):
    label: str
    value: str
    accent: str


class ViolationStat(BaseModel):
    name: str
    count: int


class RecentRequest(BaseModel):
    trace_id: str
    created_at: str
    provider: str
    policy_profile: PolicyProfileName
    status: GatewayStatus
    risk_score: float
    latency_ms: int
    user_preview: str
    output_preview: str
    violation_names: list[str]


class OverviewResponse(BaseModel):
    gateway_name: str
    environment: str
    providers: int
    requests_total: int
    blocked_total: int
    sanitized_total: int
    review_total: int
    avg_latency_ms: int
    active_policy_profiles: int
    metric_cards: list[MetricCard]
    top_violations: list[ViolationStat]


class PolicyProfileSummary(BaseModel):
    name: PolicyProfileName
    title: str
    description: str
    focus: list[str]
    request_rules: int
    output_rules: int
    best_for: str


class ProviderInfo(BaseModel):
    name: str
    display_name: str
    mode: str
    description: str


class ProvidersResponse(BaseModel):
    providers: list[ProviderInfo]


class PoliciesResponse(BaseModel):
    profiles: list[PolicyProfileSummary]


class RequestsResponse(BaseModel):
    items: list[RecentRequest]
