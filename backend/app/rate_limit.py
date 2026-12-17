from collections import deque
from collections.abc import Callable
import math
import threading
import time
from typing import Protocol

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response
from starlette.routing import Match
from starlette.types import ASGIApp

from app.config import Settings, normalize_route_path
from app.security import decode_token_email


IP_SCOPED_ROUTES: frozenset[str] = frozenset({
    "POST /auth/login",
    "POST /users",
})


class RateLimitStore(Protocol):
    """Interface de armazenamento de janelas de rate limit (permite futura troca para Redis)."""

    def consume(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]: ...

    def reset(self) -> None: ...


class InMemoryRateLimitStore:
    """Armazenamento thread-safe de janela deslizante em memória com limpeza periódica."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        max_buckets: int = 10_000,
        sweep_interval: int = 256,
    ) -> None:
        if max_buckets < 1:
            raise ValueError("max_buckets must be >= 1")
        if sweep_interval < 1:
            raise ValueError("sweep_interval must be >= 1")

        self._clock = clock
        self._max_buckets = max_buckets
        self._sweep_interval = sweep_interval
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[deque[float], int]] = {}
        self._calls = 0

    def _sweep_expired(self, now: float) -> None:
        expired_keys: list[str] = []
        for bucket_key, (timestamps, bucket_window) in self._buckets.items():
            cutoff = now - bucket_window
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                expired_keys.append(bucket_key)

        for bucket_key in expired_keys:
            del self._buckets[bucket_key]

    def consume(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        if window_seconds < 1:
            raise ValueError("window_seconds must be >= 1")
        if limit <= 0:
            return False, max(1, int(window_seconds))

        now = self._clock()
        cutoff = now - window_seconds

        with self._lock:
            self._calls += 1
            if self._calls >= self._sweep_interval:
                self._calls = 0
                self._sweep_expired(now)

            entry = self._buckets.get(key)
            if entry is not None:
                timestamps, _ = entry
                while timestamps and timestamps[0] <= cutoff:
                    timestamps.popleft()
                if not timestamps:
                    del self._buckets[key]
                    entry = None

            if entry is None:
                if len(self._buckets) >= self._max_buckets:
                    self._sweep_expired(now)
                while len(self._buckets) >= self._max_buckets:
                    oldest_key = next(iter(self._buckets))
                    del self._buckets[oldest_key]
                timestamps = deque([now])
                self._buckets[key] = (timestamps, window_seconds)
                return True, 0

            timestamps, _ = entry
            if len(timestamps) >= limit:
                retry_after = max(1, math.ceil((timestamps[0] + window_seconds) - now))
                return False, retry_after

            # Atualiza ordem de atividade para manter LRU simples sob pressão de memória
            del self._buckets[key]
            timestamps.append(now)
            self._buckets[key] = (timestamps, window_seconds)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._calls = 0


def resolve_client_ip(request: Request) -> str:
    """Resolve o IP do cliente usando o último IP não vazio de X-Forwarded-For (padrão Heroku)."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        ips = [ip.strip() for ip in forwarded_for.split(",") if ip.strip()]
        if ips:
            return ips[-1]

    if request.client and request.client.host:
        return request.client.host

    return "unknown"


def _iter_matchable_routes(request: Request):
    """Itera rotas Starlette e candidatos internos de _IncludedRouter do FastAPI."""
    for route in getattr(request.app, "routes", ()):
        if hasattr(route, "effective_candidates"):
            yield from route.effective_candidates()
        else:
            yield route


def _resolve_route_limit(
    request: Request,
    method: str,
    route_limits: dict[str, int],
) -> tuple[str | None, int | None]:
    """Resolve limite específico por rota ('METHOD /rota', '/rota' ou template FastAPI)."""
    norm_path = normalize_route_path(request.url.path)
    method_key = f"{method} {norm_path}"
    if method_key in route_limits:
        return method_key, route_limits[method_key]
    if norm_path in route_limits:
        return norm_path, route_limits[norm_path]

    if any("{" in key for key in route_limits):
        for route in _iter_matchable_routes(request):
            if not hasattr(route, "matches"):
                continue
            match, _ = route.matches(request.scope)
            route_path = getattr(route, "path", None)
            if match == Match.FULL and isinstance(route_path, str):
                template_path = normalize_route_path(route_path)
                template_method_key = f"{method} {template_path}"
                if template_method_key in route_limits:
                    return template_method_key, route_limits[template_method_key]
                if template_path in route_limits:
                    return template_path, route_limits[template_path]

    return None, None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware de rate limiting com leitura dinâmica das configurações."""

    def __init__(
        self,
        app: ASGIApp,
        store: RateLimitStore,
        app_settings: Settings,
    ) -> None:
        super().__init__(app)
        self._store = store
        self._settings = app_settings

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if not self._settings.RATE_LIMIT_ENABLED:
            return await call_next(request)

        method = request.method.upper()
        path = request.url.path

        if method == "OPTIONS" or (method == "GET" and path == "/up"):
            return await call_next(request)

        client_ip = resolve_client_ip(request)
        route_limits = self._settings.route_rate_limits_map
        matched_key, route_limit = _resolve_route_limit(request, method, route_limits)

        if matched_key in IP_SCOPED_ROUTES:
            subject = f"ip:{client_ip}"
        else:
            email = decode_token_email(request.headers.get("authorization"))
            subject = f"user:{email}" if email else f"ip:{client_ip}"

        if matched_key is not None and route_limit is not None:
            key = f"route:{matched_key}:{subject}"
            limit = route_limit
        else:
            key = subject
            limit = self._settings.RATE_LIMIT_GENERAL_MAX_REQUESTS

        window_seconds = self._settings.RATE_LIMIT_WINDOW_SECONDS
        allowed, retry_after = self._store.consume(key, limit, window_seconds)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too Many Requests"},
                headers={"Retry-After": str(max(1, retry_after))},
            )

        return await call_next(request)
