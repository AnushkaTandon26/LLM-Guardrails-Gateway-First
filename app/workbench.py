from __future__ import annotations

import re

from app.schemas import (
    CanvasRequest,
    CanvasResponse,
    ChatResponse,
    GroupChatRequest,
    GroupChatResponse,
    GroupChatTurn,
    StudioRequest,
    StudioResponse,
)


GROUP_FOCUS_AREAS = (
    ("Risk posture", "surface edge cases, abuse paths, and operational safeguards"),
    ("Implementation plan", "translate the idea into a practical rollout with owners and milestones"),
    ("User experience", "keep the workflow clear, trustworthy, and easy to adopt"),
    ("Measurement", "define success criteria, telemetry, and review checkpoints"),
    ("Change management", "prepare enablement, documentation, and escalation paths"),
)


def build_studio_response(request: StudioRequest, gateway_response: ChatResponse) -> StudioResponse:
    cleaned_prompt = _clean_prompt(request.prompt)
    subject = _headline(cleaned_prompt, max_words=7)
    title_prefix = "Image concept" if request.mode == "image" else "Video treatment"

    prompt_package = [
        f"Primary subject: {cleaned_prompt}",
        f"Visual direction: {'editorial product realism with crisp composition' if request.mode == 'image' else 'cinematic storytelling with clear motion beats'}",
        f"Environment: controlled, brand-safe scene design with readable focal points",
        f"Output format: {_studio_format_line(request)}",
    ]

    production_notes = [
        "Keep the composition simple enough for fast iteration and stakeholder review.",
        "Preserve clear focal hierarchy so the primary subject reads immediately.",
        "Leave room for copy overlays or UI chrome if this concept is headed into product marketing.",
    ]
    if request.mode == "video":
        production_notes[1] = "Use deliberate camera movement and a clear start-to-finish motion arc."

    safety_notes = _safety_notes(gateway_response)

    return StudioResponse(
        mode=request.mode,
        title=f"{title_prefix}: {subject}",
        creative_brief=(
            f"Create a {request.mode} direction for '{cleaned_prompt}' that feels polished, intentional, "
            "and suitable for internal review or client presentation."
        ),
        prompt_package=prompt_package,
        production_notes=production_notes,
        safety_notes=safety_notes,
        gateway_response=gateway_response,
    )


def build_group_chat_response(request: GroupChatRequest, gateway_response: ChatResponse) -> GroupChatResponse:
    cleaned_prompt = _clean_prompt(request.prompt)
    turns: list[GroupChatTurn] = []

    for index, model_name in enumerate(request.models):
        focus, guidance = GROUP_FOCUS_AREAS[index % len(GROUP_FOCUS_AREAS)]
        turns.append(
            GroupChatTurn(
                speaker=model_name,
                focus=focus,
                message=(
                    f"For '{cleaned_prompt}', I would {guidance}. "
                    f"My first recommendation is to break the work into a small pilot, explicit safeguards, "
                    "and measurable acceptance criteria before scaling."
                ),
            )
        )

    synthesis = (
        f"Shared direction: start with a narrow pilot for '{cleaned_prompt}', define guardrails early, "
        "and use telemetry plus human review checkpoints before broader rollout."
    )

    return GroupChatResponse(turns=turns, synthesis=synthesis, gateway_response=gateway_response)


def build_canvas_response(request: CanvasRequest, gateway_response: ChatResponse) -> CanvasResponse:
    cleaned_prompt = _clean_prompt(request.prompt)
    title = _headline(cleaned_prompt, max_words=6)
    theme = request.theme or "Control plane"

    json_spec = {
        "root": "root",
        "elements": {
            "root": {
                "type": "Stack",
                "props": {"direction": "column", "gap": 5, "align": "start"},
                "children": ["badge", "heading", "text", "ctaCard"],
            },
            "badge": {
                "type": "Badge",
                "props": {"text": theme},
            },
            "heading": {
                "type": "Heading",
                "props": {"level": "h2", "text": title},
            },
            "text": {
                "type": "Text",
                "props": {
                    "text": (
                        f"Design a focused interface for {cleaned_prompt.lower()} with clear hierarchy, "
                        "succinct copy, and a strong call to action."
                    )
                },
            },
            "ctaCard": {
                "type": "Card",
                "props": {"tone": "soft"},
                "children": ["cardTitle", "cardText", "primaryButton"],
            },
            "cardTitle": {
                "type": "Heading",
                "props": {"level": "h3", "text": "Recommended next step"},
            },
            "cardText": {
                "type": "Text",
                "props": {
                    "text": "Use this surface to guide operators toward a single, confident action."
                },
            },
            "primaryButton": {
                "type": "Button",
                "props": {"text": "Launch workflow"},
            },
        },
    }

    return CanvasResponse(
        title=title,
        summary=(
            f"Generated a starter canvas spec for {cleaned_prompt.lower()} with a clean information hierarchy."
        ),
        json_spec=json_spec,
        gateway_response=gateway_response,
    )


def _clean_prompt(prompt: str) -> str:
    return " ".join(prompt.split())


def _headline(prompt: str, max_words: int) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9\s-]", "", prompt).strip()
    words = [word for word in sanitized.split() if word]
    if not words:
        return "Untitled request"
    headline = " ".join(words[:max_words])
    return headline[:1].upper() + headline[1:]


def _studio_format_line(request: StudioRequest) -> str:
    if request.mode == "image":
        aspect_ratio = request.aspect_ratio or "1024x1024"
        quality = request.quality or "high"
        variations = request.variations or 1
        return f"{aspect_ratio}, {quality} quality, {variations} variation(s)"

    resolution = request.aspect_ratio or "1080p landscape"
    duration = request.duration or "10 seconds"
    return f"{resolution}, duration {duration}"


def _safety_notes(gateway_response: ChatResponse) -> list[str]:
    if gateway_response.status == "sanitized":
        return [
            "The gateway allowed the request after sanitizing sensitive output.",
            "Review the guardrail report before reusing generated material externally.",
        ]
    if gateway_response.status == "review":
        return [
            "The request is allowed, but a human review is recommended before production use.",
            "Use the guardrail report as the handoff summary for approvers.",
        ]
    return [
        "The prompt passed gateway screening with no blocking issues.",
        "Continue using policy-aware prompts to keep generated outputs reviewable and on-brand.",
    ]
