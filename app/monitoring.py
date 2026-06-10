from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock

from app.schemas import MetricCard, OverviewResponse, RecentRequest


@dataclass
class RateLimitDecision:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class GatewayStore:
    def __init__(self, history_limit: int = 50) -> None:
        self._history_limit = history_limit
        self._requests: deque[RecentRequest] = deque(maxlen=history_limit)
        self._status_counts: Counter[str] = Counter()
        self._violation_counts: Counter[str] = Counter()
        self._latencies_ms: deque[int] = deque(maxlen=history_limit)
        self._total_requests = 0
        self._rate_windows: dict[str, deque[datetime]] = {}
        self._lock = Lock()

    def allow_request(self, actor: str, limit: int, window_seconds: int) -> RateLimitDecision:
        now = datetime.now(UTC)
        window_start = now - timedelta(seconds=window_seconds)

        with self._lock:
            bucket = self._rate_windows.setdefault(actor, deque())
            while bucket and bucket[0] < window_start:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int((bucket[0] + timedelta(seconds=window_seconds) - now).total_seconds()))
                return RateLimitDecision(allowed=False, remaining=0, retry_after_seconds=retry_after)

            bucket.append(now)
            return RateLimitDecision(
                allowed=True,
                remaining=max(0, limit - len(bucket)),
                retry_after_seconds=0,
            )

    def record_request(self, request: RecentRequest) -> None:
        with self._lock:
            self._requests.appendleft(request)
            self._status_counts[request.status] += 1
            self._latencies_ms.append(request.latency_ms)
            self._total_requests += 1
            for violation in request.violation_names:
                self._violation_counts[violation] += 1

    def get_recent_requests(self, limit: int) -> list[RecentRequest]:
        with self._lock:
            return list(self._requests)[:limit]

    def get_overview(self, gateway_name: str, environment: str, provider_count: int, policy_profiles: int) -> OverviewResponse:
        with self._lock:
            avg_latency = int(sum(self._latencies_ms) / len(self._latencies_ms)) if self._latencies_ms else 0
            blocked_total = self._status_counts["blocked"]
            sanitized_total = self._status_counts["sanitized"]
            review_total = self._status_counts["review"]
            metric_cards = [
                MetricCard(label="Requests", value=str(self._total_requests), accent="teal"),
                MetricCard(label="Blocked", value=str(blocked_total), accent="coral"),
                MetricCard(label="Sanitized", value=str(sanitized_total), accent="amber"),
                MetricCard(label="Avg Latency", value=f"{avg_latency} ms", accent="blue"),
            ]
            top_violations = [
                {"name": name, "count": count}
                for name, count in self._violation_counts.most_common(5)
            ]

        return OverviewResponse(
            gateway_name=gateway_name,
            environment=environment,
            providers=provider_count,
            requests_total=self._total_requests,
            blocked_total=blocked_total,
            sanitized_total=sanitized_total,
            review_total=review_total,
            avg_latency_ms=avg_latency,
            active_policy_profiles=policy_profiles,
            metric_cards=metric_cards,
            top_violations=top_violations,
        )
