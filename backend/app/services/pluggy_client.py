import re
from threading import Lock
import time
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from fastapi import Request
import httpx

from app.config import Settings, settings

# Pluggy apiKey expires after 2 hours (7200s); cache for 1h45m (6300s).
API_KEY_CACHE_TTL_SECONDS = 6300.0
MAX_ACCOUNT_PAGES = 20
MAX_TRANSACTION_PAGES = 10
_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _extract_next_cursor(next_value: Any) -> str | None:
    """Extrai o cursor `after` retornado por `/v2/transactions` (URL completa ou token direto)."""
    if not isinstance(next_value, str):
        return None
    cleaned = next_value.strip()
    if not cleaned:
        return None
    if "?" in cleaned or "://" in cleaned:
        parsed_qs = parse_qs(urlparse(cleaned).query)
        after_values = parsed_qs.get("after")
        if after_values and isinstance(after_values[0], str) and after_values[0].strip():
            return after_values[0].strip()
        return None
    return cleaned


def _validate_item_id(item_id: str) -> str:
    cleaned = item_id.strip() if isinstance(item_id, str) else ""
    if not _ITEM_ID_RE.match(cleaned):
        raise PluggyError("Invalid Pluggy item_id format")
    return cleaned


class PluggyError(Exception):
    """Erro retornado ao consultar ou autenticar na API da Pluggy."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class PluggyNotConfiguredError(PluggyError):
    """Credenciais da Pluggy não configuradas no ambiente."""


class PluggyClient:
    """Cliente HTTP síncrono gerenciado pelo lifespan da aplicação para falar com a Pluggy."""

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

        self._api_key: str | None = None
        self._api_key_expires_at: float = 0.0
        self._lock = Lock()
        self._owns_http_client = http_client is None
        self._http_client = (
            http_client if http_client is not None else httpx.Client(timeout=self.timeout_seconds)
        )

    def close(self) -> None:
        """Fecha o pool HTTP caso tenha sido criado por esta instância."""
        if self._owns_http_client:
            self._http_client.close()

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
            return self._http_client.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise PluggyError("Pluggy API request timed out") from exc
        except httpx.HTTPError as exc:
            raise PluggyError(f"Pluggy API connection error: {exc}") from exc

    def _get_api_key(self, *, force_refresh: bool = False) -> str:
        if not self.client_id or not self.client_secret:
            raise PluggyNotConfiguredError("Pluggy credentials are not configured")

        if not force_refresh:
            now = time.monotonic()
            with self._lock:
                if self._api_key is not None and now < self._api_key_expires_at:
                    return self._api_key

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

        with self._lock:
            self._api_key = api_key
            self._api_key_expires_at = time.monotonic() + API_KEY_CACHE_TTL_SECONDS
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
        clean_id = _validate_item_id(item_id)
        return self._request("GET", f"/items/{quote(clean_id, safe='')}")

    def list_accounts(
        self,
        item_id: str,
        *,
        account_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista contas de um Item com paginação limitada, opcionalmente filtrando por `type`."""
        clean_id = _validate_item_id(item_id)
        accounts: list[dict[str, Any]] = []
        page = 1

        while True:
            params: dict[str, Any] = {
                "itemId": clean_id,
                "page": page,
                "pageSize": 500,
            }
            if account_type is not None:
                params["type"] = account_type

            payload = self._request("GET", "/accounts", params=params)
            results = payload.get("results") or []
            for account in results:
                if not isinstance(account, dict):
                    continue
                if account_type is not None and account.get("type") != account_type:
                    continue
                accounts.append(account)

            try:
                total_pages = max(1, int(payload.get("totalPages") or 1))
            except (TypeError, ValueError):
                total_pages = 1
            if page >= min(total_pages, MAX_ACCOUNT_PAGES) or not results:
                break
            page += 1

        return accounts

    def list_bank_accounts(self, item_id: str) -> list[dict[str, Any]]:
        """Lista contas do tipo BANK (corrente/poupança) de um Item com paginação."""
        return self.list_accounts(item_id, account_type="BANK")

    def list_transactions(
        self,
        account_id: str,
        *,
        created_at_from: str | None = None,
        date_from: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista transações de uma conta via `/v2/transactions` com paginação por cursor limitada."""
        clean_account_id = _validate_item_id(account_id)
        if created_at_from and date_from:
            raise ValueError("Cannot combine created_at_from and date_from")

        transactions: list[dict[str, Any]] = []
        seen_cursors: set[str] = set()
        cursor: str | None = None

        for _ in range(MAX_TRANSACTION_PAGES):
            params: dict[str, Any] = {
                "accountId": clean_account_id,
            }
            if created_at_from:
                params["createdAtFrom"] = created_at_from
            elif date_from:
                params["dateFrom"] = date_from
            if cursor is not None:
                params["after"] = cursor

            payload = self._request("GET", "/v2/transactions", params=params)
            results = payload.get("results") or []
            if not isinstance(results, list) or not results:
                break

            for tx in results:
                if isinstance(tx, dict):
                    transactions.append(tx)

            next_cursor = _extract_next_cursor(payload.get("next"))
            if not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        return transactions


def build_pluggy_client(app_settings: Settings = settings) -> PluggyClient | None:
    """Cria uma instância de PluggyClient se as credenciais estiverem configuradas."""
    if not app_settings.pluggy_configured:
        return None
    return PluggyClient(
        client_id=app_settings.PLUGGY_CLIENT_ID,
        client_secret=app_settings.PLUGGY_CLIENT_SECRET,
        base_url=app_settings.PLUGGY_API_BASE_URL,
        timeout_seconds=app_settings.PLUGGY_TIMEOUT_SECONDS,
    )


def get_pluggy_client(request: Request) -> PluggyClient | None:
    """Dependência FastAPI que retorna o PluggyClient gerenciado em `app.state`."""
    return getattr(request.app.state, "pluggy_client", None)
