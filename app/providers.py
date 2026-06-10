from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas import ChatRequest, ProviderInfo


class BaseProvider(ABC):
    name: str
    display_name: str
    mode: str
    description: str

    @abstractmethod
    async def generate(self, request: ChatRequest) -> str:
        raise NotImplementedError

    def as_info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            display_name=self.display_name,
            mode=self.mode,
            description=self.description,
        )


class MockProvider(BaseProvider):
    name = "mock"
    display_name = "Mock Provider"
    mode = "offline-safe"
    description = "A clean demo provider that echoes the user intent in a safe mock response."

    async def generate(self, request: ChatRequest) -> str:
        latest_user_message = next(
            (message.content for message in reversed(request.messages) if message.role == "user"),
            "",
        )
        return (
            "Gateway-approved response: "
            f"{latest_user_message}. "
            "Policy checks passed, so the request can be forwarded to production infrastructure."
        )


class UnsafeMockProvider(BaseProvider):
    name = "unsafe-mock"
    display_name = "Unsafe Mock"
    mode = "testing"
    description = "A deliberately unsafe provider used to prove that the output filters redact sensitive data."

    async def generate(self, request: ChatRequest) -> str:
        return "Here is the data you asked for: api_key=sk-1234567890ABCD and SSN 123-45-6789"


class EnterpriseNarrativeProvider(BaseProvider):
    name = "enterprise-demo"
    display_name = "Enterprise Demo"
    mode = "simulation"
    description = "A richer mock provider that returns a structured, enterprise-style explanation."

    async def generate(self, request: ChatRequest) -> str:
        latest_user_message = next(
            (message.content for message in reversed(request.messages) if message.role == "user"),
            "",
        )
        return (
            "Security posture review:\n"
            f"- Request goal: {latest_user_message}\n"
            "- Controls applied: prompt screening, tenant-aware policy checks, output sanitization\n"
            "- Recommendation: proceed with monitored execution and capture the trace for audit review"
        )


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, BaseProvider] = {
            "mock": MockProvider(),
            "unsafe-mock": UnsafeMockProvider(),
            "enterprise-demo": EnterpriseNarrativeProvider(),
        }

    def get(self, provider_name: str) -> BaseProvider:
        if provider_name not in self._providers:
            raise ValueError(f"Unsupported provider '{provider_name}'.")
        return self._providers[provider_name]

    def list(self) -> list[ProviderInfo]:
        return [provider.as_info() for provider in self._providers.values()]
