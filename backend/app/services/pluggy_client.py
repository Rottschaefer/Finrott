from threading import Lock
import time
from typing import Any

import httpx

from app.config import settings

# Pluggy apiKey expires after 2 hours (7200s); cache for 1h45m (6300s).
API_KEY_CACHE_TTL_SECONDS = 6300.0
_API_KEY_CACHE: dict[tuple[str, str, str], tuple[str, float]] = {}
_CACHE_LOCK = Lock()


class PluggyError(Exception):
    """Erro retornado ao consultar ou autenticar na API da Pluggy."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class PluggyNotConfiguredError(PluggyError):
    """Credenciais da Pluggy não configuradas no ambiente."""


def clear_api_key_cache() -> None:
    """Limpa o cache em memória de apiKeys (útil em testes)."""
    with _CACHE_LOCK:
        _API_KEY_CACHE.clear()


class PluggyClient:
    """Cliente HTTP síncrono mínimo para autenticação e leitura de contas na Pluggy."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        base_url: str = "https://api.pluggy.ai",
        timeout_seconds: float = 8.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def _send(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        url = f"{self.base_url}{path}"
        try:
            if self._http_client is not None:
                return self._http_client.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    json=json_body,
                    timeout=self.timeout_seconds,
                )
            with httpx.Client(timeout=self.timeout_seconds) as client:
                return client.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    json=json_body,
                )
        except httpx.TimeoutException as exc:
            raise PluggyError("Pluggy API request timed out") from exc
        except httpx.HTTPError as exc:
            raise PluggyError(f"Pluggy API connection error: {exc}") from exc

    def _get_api_key(self, *, force_refresh: bool = False) -> str:
        if not self.client_id or not self.client_secret:
            raise PluggyNotConfiguredError("Pluggy credentials are not configured")

        cache_key = (self.base_url, self.client_id, self.client_secret)
        now = time.monotonic()

        if not force_refresh:
            with _CACHE_LOCK:
                cached = _API_KEY_CACHE.get(cache_key)
                if cached is not None:
                    token, expires_at = cached
                    if now < expires_at:
                        return token

        response = self._send(
            "POST",
            "/auth",
            headers={"Content-Type": "application/json"},
            json_body={
                "clientId": self.client_id,
                "clientSecret": self.client_secret,
            },
        )
        if response.status_code >= 400:
            raise PluggyError(
                f"Pluggy authentication failed ({response.status_code})",
                status_code=response.status_code,
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise PluggyError("Invalid JSON in Pluggy auth response") from exc

        api_key = payload.get("apiKey") if isinstance(payload, dict) else None
        if not api_key or not isinstance(api_key, str):
            raise PluggyError("Pluggy auth response missing apiKey")

        with _CACHE_LOCK:
            _API_KEY_CACHE[cache_key] = (api_key, time.monotonic() + API_KEY_CACHE_TTL_SECONDS)
        return api_key

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        api_key = self._get_api_key()
        response = self._send(
            method,
            path,
            headers={"X-API-KEY": api_key},
            params=params,
        )
        if response.status_code == 401:
            api_key = self._get_api_key(force_refresh=True)
            response = self._send(
                method,
                path,
                headers={"X-API-KEY": api_key},
                params=params,
            )

        if response.status_code >= 400:
            raise PluggyError(
                f"Pluggy API request failed ({response.status_code}) on {path}",
                status_code=response.status_code,
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise PluggyError(f"Invalid JSON in Pluggy response on {path}") from exc

        if not isinstance(payload, dict):
            raise PluggyError(f"Unexpected Pluggy response structure on {path}")
        return payload

    def get_item(self, item_id: str) -> dict[str, Any]:
        """Recupera metadados do Item (conexão e conector bancário) na Pluggy."""
        return self._request("GET", f"/items/{item_id}")

    def list_bank_accounts(self, item_id: str) -> list[dict[str, Any]]:
        """Lista contas do tipo BANK (corrente/poupança) de um Item com paginação."""
        accounts: list[dict[str, Any]] = []
        page = 1

        while True:
            payload = self._request(
                "GET",
                "/accounts",
                params={
                    "itemId": item_id,
                    "type": "BANK",
                    "page": page,
                    "pageSize": 500,
                },
            )
            results = payload.get("results") or []
            for account in results:
                if isinstance(account, dict) and account.get("type") == "BANK":
                    accounts.append(account)

            total_pages = int(payload.get("totalPages") or 1)
            if page >= total_pages or not results:
                break
            page += 1

        return accounts


def get_pluggy_client() -> PluggyClient | None:
    """Dependência FastAPI que retorna o PluggyClient configurado ou None se desativado."""
    if not settings.pluggy_configured:
        return None
    return PluggyClient(
        client_id=settings.PLUGGY_CLIENT_ID,
        client_secret=settings.PLUGGY_CLIENT_SECRET,
        base_url=settings.PLUGGY_API_BASE_URL,
        timeout_seconds=settings.PLUGGY_TIMEOUT_SECONDS,
    )
