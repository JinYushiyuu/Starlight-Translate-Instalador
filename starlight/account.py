"""Cliente da API pública de contas do Phantasie Translate."""
from __future__ import annotations

from threading import RLock
from typing import Optional
from urllib.parse import quote

import requests

API_ORIGIN = "https://www.phantasietranslate.com.br"
OAUTH_PROVIDERS = ("google", "discord")


class AccountError(Exception):
    """Erro seguro para exibição na interface, sem detalhes de transporte."""


class AccountClient:
    def __init__(self) -> None:
        self._http = requests.Session()
        self._http.headers.update({"Accept": "application/json"})
        self._lock = RLock()
        self.user: Optional[dict] = None

    def _request(self, method: str, route: str, *, payload=None, params=None) -> dict:
        url = f"{API_ORIGIN}/api/auth/{route}"
        with self._lock:
            try:
                response = self._http.request(
                    method,
                    url,
                    json=payload,
                    params=params,
                    headers={
                        **({"Content-Type": "application/json"} if payload is not None else {}),
                        **({"Cache-Control": "no-store"} if method == "GET" and route in ("session", "favorites") else {}),
                    },
                    timeout=12,
                    allow_redirects=False,
                )
            except requests.RequestException:
                raise AccountError("Não foi possível conectar à API oficial. Verifique sua conexão.") from None

            content_type = response.headers.get("Content-Type", "").lower()
            if "application/json" not in content_type and "+json" not in content_type:
                if response.status_code == 401:
                    self.user = None
                    self._http.cookies.clear()
                    raise AccountError("Sua sessão expirou. Entre novamente.")
                raise AccountError("A API oficial retornou uma resposta inválida ou indisponível.")

            try:
                data = response.json()
            except ValueError:
                raise AccountError("A API oficial retornou JSON inválido.") from None
            if not isinstance(data, dict):
                raise AccountError("A API oficial retornou dados em formato inesperado.")
            if not response.ok:
                if response.status_code == 401:
                    self.user = None
                    self._http.cookies.clear()
                    raise AccountError("Sessão inválida ou credenciais incorretas.")
                message = data.get("error")
                if isinstance(message, str) and message.strip():
                    raise AccountError(message.strip()[:240])
                raise AccountError(f"A API oficial recusou a solicitação (HTTP {response.status_code}).")
            return data

    @staticmethod
    def _public_user(value) -> Optional[dict]:
        if not isinstance(value, dict):
            return None
        role = value.get("role")
        return {
            "id": str(value.get("id") or ""),
            "username": str(value.get("username") or value.get("name") or ""),
            "email": str(value.get("email") or ""),
            "role": role if isinstance(role, str) else "",
        }

    def refresh_session(self) -> Optional[dict]:
        data = self._request("GET", "session")
        self.user = self._public_user(data.get("user"))
        return self.user

    def login(self, email: str, password: str) -> Optional[dict]:
        self._request("POST", "login", payload={"email": email, "password": password})
        return self.refresh_session()

    def register(self, username: str, email: str, password: str) -> Optional[dict]:
        self._request(
            "POST", "register",
            payload={"username": username, "email": email, "password": password},
        )
        return self.refresh_session()

    def logout(self) -> None:
        self._request("POST", "logout")
        with self._lock:
            self._http.cookies.clear()
            self.user = None

    def favorites(self) -> list[str]:
        data = self._request("GET", "favorites")
        return self._favorites_from(data)

    def add_favorite(self, content_id: str) -> list[str]:
        data = self._request("POST", "favorites", payload={"contentId": content_id})
        return self._favorites_from(data)

    def remove_favorite(self, content_id: str) -> list[str]:
        data = self._request("DELETE", "favorites", params={"contentId": content_id})
        return self._favorites_from(data)

    def import_favorites(self, content_ids: list[str]) -> list[str]:
        data = self._request("PUT", "favorites", payload={"favorites": content_ids})
        return self._favorites_from(data)

    @staticmethod
    def _favorites_from(data: dict) -> list[str]:
        values = data.get("favorites")
        if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
            raise AccountError("A API oficial retornou uma lista de favoritos inválida.")
        return list(dict.fromkeys(item for item in values if item))

    @staticmethod
    def oauth_url(provider: str) -> str:
        if provider not in OAUTH_PROVIDERS:
            raise ValueError("Provedor OAuth não permitido.")
        return f"{API_ORIGIN}/api/auth/oauth/{quote(provider, safe='')}?intent=login"


_client = AccountClient()


def get_client() -> AccountClient:
    """Sessão e cookie ficam somente na memória deste processo."""
    return _client
