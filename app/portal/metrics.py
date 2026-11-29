"""Prometheus metrics. Served on their own port (9100), which no Ingress routes to, so the
numbers are never public. The path label is the route template ("/api/employees/{employee_id}"),
never the raw URL, to keep the number of series small."""
import time

from prometheus_client import Counter, Histogram

REQUESTS = Counter("portal_requests_total", "HTTP requests", ["path", "status"])
ONBOARD = Counter("portal_onboard_requests_total", "Onboarding requests accepted")
OFFBOARD = Counter("portal_offboard_requests_total", "Offboarding requests accepted")
LATENCY = Histogram("portal_request_seconds", "Request duration in seconds", ["path"])


class MetricsMiddleware:
    """Plain ASGI middleware: the router stores the matched route in the shared scope, so it is
    readable here after the request has been handled."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        status = {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            route = scope.get("route")
            path = getattr(route, "path", "unmatched")
            LATENCY.labels(path).observe(time.perf_counter() - start)
            REQUESTS.labels(path, str(status["code"])).inc()
