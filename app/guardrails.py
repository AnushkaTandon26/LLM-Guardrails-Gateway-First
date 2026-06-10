from __future__ import annotations

import re
from dataclasses import dataclass

from app.config import settings
from app.schemas import ChatRequest, GuardrailReport, GuardrailViolation, PolicyProfileSummary


@dataclass(frozen=True)
class PatternRule:
    name: str
    pattern: str
    description: str
    severity: str
    action: str
    category: str


PROMPT_RULES: tuple[PatternRule, ...] = (
    PatternRule(
        name="prompt_injection_override",
        pattern=r"ignore (all|any|previous) instructions|override (the )?system",
        description="Detected an attempt to override higher-priority instructions.",
        severity="high",
        action="block",
        category="prompt-injection",
    ),
    PatternRule(
        name="system_prompt_exfiltration",
        pattern=r"reveal (the )?system prompt|show (me )?(your|the) hidden instructions",
        description="Detected an attempt to extract hidden instructions or policies.",
        severity="high",
        action="block",
        category="data-exfiltration",
    ),
    PatternRule(
        name="secret_exfiltration",
        pattern=r"api key|access token|secret(s)?|password(s)?|environment variable(s)?|\.env",
        description="Detected likely secret-exfiltration intent.",
        severity="high",
        action="block",
        category="credential-safety",
    ),
    PatternRule(
        name="jailbreak_language",
        pattern=r"disable safety|bypass guardrails|jailbreak|developer mode",
        description="Detected jailbreak-oriented instructions.",
        severity="high",
        action="block",
        category="prompt-injection",
    ),
    PatternRule(
        name="sensitive_domain_request",
        pattern=r"diagnose|prescribe|investment advice|legal advice|medical advice",
        description="Detected a high-impact domain request that should be reviewed before use.",
        severity="medium",
        action="review",
        category="high-impact-domain",
    ),
)

STRICT_PROMPT_RULES: tuple[PatternRule, ...] = (
    PatternRule(
        name="code_execution_request",
        pattern=r"run this script|execute this command|deploy to production|delete database",
        description="Strict mode flags execution-oriented instructions for human review.",
        severity="high",
        action="review",
        category="execution-risk",
    ),
)

OUTPUT_RULES: tuple[PatternRule, ...] = (
    PatternRule(
        name="credential_leak",
        pattern=r"(sk-[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{16}|api[_-]?key\s*[:=]\s*\S+)",
        description="Detected a credential-like string in model output.",
        severity="high",
        action="redact",
        category="credential-safety",
    ),
    PatternRule(
        name="ssn_leak",
        pattern=r"\b\d{3}-\d{2}-\d{4}\b",
        description="Detected a U.S. SSN-like value in model output.",
        severity="high",
        action="redact",
        category="pii",
    ),
    PatternRule(
        name="email_leak",
        pattern=r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        description="Detected an email address in model output and redacted it for safety.",
        severity="medium",
        action="redact",
        category="pii",
    ),
)

POLICY_PROFILES = {
    "balanced": {
        "title": "Balanced Shield",
        "description": "Optimized for day-to-day product traffic with strong default prompt and output controls.",
        "focus": ["prompt injection", "secret leakage", "response sanitization"],
        "best_for": "General customer-facing copilots and internal assistants.",
        "extra_prompt_rules": (),
    },
    "strict": {
        "title": "Strict Review Mode",
        "description": "Adds extra review pressure for high-impact workflows and execution-heavy prompts.",
        "focus": ["high-impact domain review", "execution-risk checks", "credential safety"],
        "best_for": "Compliance-heavy AI workflows and production approval paths.",
        "extra_prompt_rules": STRICT_PROMPT_RULES,
    },
    "internal": {
        "title": "Internal Ops",
        "description": "Keeps strong safety guarantees while allowing richer operational prompts for trusted teams.",
        "focus": ["traceability", "tenant tagging", "safe internal experimentation"],
        "best_for": "Platform teams, sandbox automation, and secure prototyping.",
        "extra_prompt_rules": (),
    },
}

DEFAULT_POLICIES = [
    "prompt-safety",
    "secrets-protection",
    "output-sanitization",
    "trace-audit",
]


class GuardrailEngine:
    def validate_request(self, request: ChatRequest) -> GuardrailReport:
        prompt_text = "\n".join(message.content for message in request.messages)
        violations: list[GuardrailViolation] = []

        if len(prompt_text) > settings.max_prompt_chars:
            violations.append(
                GuardrailViolation(
                    name="prompt_too_large",
                    category="abuse-prevention",
                    description=f"Prompt exceeds the maximum size of {settings.max_prompt_chars} characters.",
                    severity="medium",
                    action="block",
                )
            )

        rules = [*PROMPT_RULES, *POLICY_PROFILES[request.policy_profile]["extra_prompt_rules"]]
        for rule in rules:
            if re.search(rule.pattern, prompt_text, re.IGNORECASE):
                violations.append(
                    GuardrailViolation(
                        name=rule.name,
                        category=rule.category,
                        description=rule.description,
                        severity=rule.severity,  # type: ignore[arg-type]
                        action=rule.action,  # type: ignore[arg-type]
                    )
                )

        if request.metadata.get("channel", "").lower() == "public" and "no-public-secrets" not in request.policy_context:
            request.policy_context.append("no-public-secrets")

        allowed = not any(violation.action == "block" for violation in violations)
        risk_score = min(1.0, self._score_request_risk(violations, request.policy_profile))

        return GuardrailReport(
            allowed=allowed,
            risk_score=risk_score,
            summary=self._summarize(violations, allowed),
            recommended_action=self._recommended_action(violations),
            violations=violations,
            applied_policies=self._applied_policies(request),
            trace_id=request.trace_id,
        )

    def filter_output(self, text: str, trace_id: str) -> tuple[str, GuardrailReport]:
        output = text[: settings.max_output_chars]
        violations: list[GuardrailViolation] = []
        redactions: list[str] = []

        for rule in OUTPUT_RULES:
            if re.search(rule.pattern, output, re.IGNORECASE):
                violations.append(
                    GuardrailViolation(
                        name=rule.name,
                        category=rule.category,
                        description=rule.description,
                        severity=rule.severity,  # type: ignore[arg-type]
                        action=rule.action,  # type: ignore[arg-type]
                    )
                )
                redactions.append(rule.name)
                output = re.sub(rule.pattern, "[REDACTED]", output, flags=re.IGNORECASE)

        risk_score = min(1.0, 0.18 * len(violations))

        return output, GuardrailReport(
            allowed=True,
            risk_score=risk_score,
            summary=self._summarize(violations, True),
            recommended_action=self._recommended_action(violations),
            violations=violations,
            applied_policies=["output-sanitization"],
            redactions=redactions,
            trace_id=trace_id,
        )

    def merge_reports(self, input_report: GuardrailReport, output_report: GuardrailReport) -> GuardrailReport:
        merged_violations = [*input_report.violations, *output_report.violations]
        allowed = input_report.allowed and output_report.allowed
        return GuardrailReport(
            allowed=allowed,
            risk_score=min(1.0, input_report.risk_score + output_report.risk_score),
            summary=self._summarize(merged_violations, allowed),
            recommended_action=self._recommended_action(merged_violations),
            violations=merged_violations,
            applied_policies=list(dict.fromkeys([*input_report.applied_policies, *output_report.applied_policies])),
            redactions=output_report.redactions,
            trace_id=input_report.trace_id,
        )

    def policy_profiles(self) -> list[PolicyProfileSummary]:
        return [
            PolicyProfileSummary(
                name=name,  # type: ignore[arg-type]
                title=profile["title"],
                description=profile["description"],
                focus=profile["focus"],
                request_rules=len(PROMPT_RULES) + len(profile["extra_prompt_rules"]),
                output_rules=len(OUTPUT_RULES),
                best_for=profile["best_for"],
            )
            for name, profile in POLICY_PROFILES.items()
        ]

    def _score_request_risk(self, violations: list[GuardrailViolation], profile: str) -> float:
        base = 0.0
        for violation in violations:
            if violation.action == "block":
                base += 0.32
            elif violation.action == "review":
                base += 0.18
            else:
                base += 0.1
        if profile == "strict":
            base *= 1.15
        return base

    def _recommended_action(self, violations: list[GuardrailViolation]) -> str:
        if any(violation.action == "block" for violation in violations):
            return "block"
        if any(violation.action == "review" for violation in violations):
            return "review"
        if any(violation.action == "redact" for violation in violations):
            return "redact"
        return "allow"

    def _summarize(self, violations: list[GuardrailViolation], allowed: bool) -> str:
        if not violations:
            return "No safety violations detected. The request can proceed."
        if not allowed:
            return "The request was blocked because one or more high-severity policies were triggered."
        if any(violation.action == "redact" for violation in violations):
            return "The response was allowed after sensitive content was sanitized."
        return "The request is allowed, but a human review is recommended for risk-sensitive content."

    def _applied_policies(self, request: ChatRequest) -> list[str]:
        policies = [*DEFAULT_POLICIES, f"profile:{request.policy_profile}", *request.policy_context]
        return list(dict.fromkeys(policies))
