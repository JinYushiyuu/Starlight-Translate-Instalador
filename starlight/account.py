"""Cliente da API pública de contas do Phantasie Translate."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
from threading import RLock
from typing import Callable, Iterable, Optional
from urllib.parse import quote, urljoin, urlparse

import requests

from . import paths
from .browser_login import BrowserLogin

API_ORIGIN = "https://www.phantasietranslate.com.br"
OAUTH_PROVIDERS = ("google", "discord")
SESSION_FILE = "account_session.json"
MAX_AVATAR_BYTES = 3 * 1024 * 1024
AVATAR_HOSTS = ("www.phantasietranslate.com.br", "media.phantasietranslate.com.br", "cdn.discordapp.com")

# Jogos do instalador cujo ID no site é outro e não está no phantasie_slug do catálogo.
SITE_IDS = {
    "atelier-yumia": "atelier-yumia-a-alquimista-das-memorias-e-a-terra-imaginada",
    "atelier-karia": "atelier-karia-o-reino-noturno-e-o-guia-de-memorias",
    "atelier-marie-remake": "atelier-marie-remake-a-alquimista-de-salburg",
    "atelier-resleriana": "atelier-resleriana-a-alquimista-vermelha-e-o-guardiao-branco",
    "persona-5-royal": "persona5-royal",
    "kingdom-hearts-melody-of-memory": "kh-melody",
}


def is_favorite(game_id: str, phantasie_slug: str, favorites: Iterable[str]) -> bool:
    ids = {game_id, phantasie_slug, SITE_IDS.get(game_id, "")} - {""}
    return not ids.isdisjoint(favorites)


class AccountError(Exception):
    """Erro seguro para exibição na interface, sem detalhes de transporte."""


class AccountClient:
    def __init__(self) -> None:
        self._http = requests.Session()
        self._http.headers.update({"Accept": "application/json"})
        self._lock = RLock()
        self.user: Optional[dict] = None
        self._remember = False

    # -- sessão guardada (só o cookie; a senha nunca é gravada) --------------- #
    @staticmethod
    def has_saved_session() -> bool:
        return (paths.config_dir() / SESSION_FILE).is_file()

    def _save_session(self) -> None:
        cookies = [
            {"name": c.name, "value": c.value, "domain": c.domain, "path": c.path,
             "secure": bool(c.secure), "expires": c.expires}
            for c in self._http.cookies
        ]
        target = paths.config_dir() / SESSION_FILE
        tmp = target.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cookies, f)
        tmp.replace(target)

    def _forget_session(self) -> None:
        self.user = None
        self._remember = False
        self._http.cookies.clear()
        try:
            (paths.config_dir() / SESSION_FILE).unlink(missing_ok=True)
        except OSError:
            pass

    def restore(self) -> Optional[dict]:
        """Reabre a sessão guardada. Sem internet, mantém o arquivo para a próxima vez."""
        with self._lock:
            try:
                cookies = json.loads((paths.config_dir() / SESSION_FILE).read_text(encoding="utf-8"))
                for c in cookies:
                    self._http.cookies.set(
                        c["name"], c["value"], domain=c["domain"], path=c["path"],
                        secure=c["secure"], expires=c["expires"],
                    )
            except FileNotFoundError:
                return None
            except (OSError, ValueError, KeyError, TypeError):
                self._forget_session()
                return None
            self._remember = True
            user = self.refresh_session()
            if user is None:
                self._forget_session()
            return user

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
                    self._forget_session()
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
                    self._forget_session()
                    raise AccountError(
                        "E-mail ou senha incorretos." if route == "login" else "Sessão inválida. Entre novamente."
                    )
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
        color = str(value.get("avatarColor") or "")
        return {
            "id": str(value.get("id") or ""),
            "username": str(value.get("username") or value.get("name") or ""),
            "email": str(value.get("email") or ""),
            "role": role if isinstance(role, str) else "",
            "avatar": str(value.get("avatarImage") or ""),
            "avatar_color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "",
        }

    def refresh_session(self) -> Optional[dict]:
        data = self._request("GET", "session")
        self.user = self._public_user(data.get("user"))
        if self.user and self._remember:
            try:
                self._save_session()  # o site pode renovar o cookie
            except OSError:
                pass  # sem permissão de escrita: a sessão vale só até fechar
        return self.user

    def login(self, email: str, password: str, remember: bool = False) -> Optional[dict]:
        with self._lock:
            self._forget_session()
            self._request("POST", "login", payload={"email": email, "password": password})
            self._remember = remember
            return self.refresh_session()

    @staticmethod
    def browser_login_available() -> bool:
        """O site já aceita devolver o login ao instalador? Qualquer falha conta como não."""
        try:
            r = requests.get(f"{API_ORIGIN}/api/auth/installer", timeout=8, allow_redirects=False,
                             headers={"Accept": "application/json"})
            data = r.json() if r.status_code == 200 else None
        except (requests.RequestException, ValueError):
            return False
        return isinstance(data, dict) and data.get("available") is True

    def login_with_browser(
        self, open_url: Callable[[str], None], cancelled: Callable[[], bool], remember: bool = False,
    ) -> Optional[dict]:
        """Entra pelo site (Google, Discord ou senha). None se cancelado aqui."""
        try:
            attempt = BrowserLogin()
        except OSError:
            raise AccountError("Não foi possível preparar o login pelo navegador.") from None
        with attempt:
            open_url(attempt.url(API_ORIGIN))
            answer = attempt.wait(cancelled)
        if cancelled():
            return None
        if answer is None:
            raise AccountError("O login no navegador demorou demais. Tente de novo.")
        if answer.get("error"):
            raise AccountError("O login foi cancelado no site.")
        with self._lock:
            self._forget_session()
            self._request("POST", "installer/token", payload={
                "code": answer["code"], "code_verifier": attempt.verifier,
            })
            self._remember = remember
            return self.refresh_session()

    def register(self, username: str, email: str, password: str) -> Optional[dict]:
        self._request(
            "POST", "register",
            payload={"username": username, "email": email, "password": password},
        )
        return self.refresh_session()

    def logout(self) -> None:
        """Sai da conta neste computador mesmo que o site não responda."""
        with self._lock:
            try:
                self._request("POST", "logout")
            finally:
                self._forget_session()

    def avatar_bytes(self) -> bytes:
        """Foto do perfil, ou vazio. Baixada sem os cookies da conta."""
        source = (self.user or {}).get("avatar", "")
        if source.startswith("data:image/"):
            head, _, body = source.partition(",")
            if not head.endswith(";base64") or len(body) > MAX_AVATAR_BYTES * 4 // 3 + 4:
                return b""
            try:
                return base64.b64decode(body, validate=True)
            except (binascii.Error, ValueError):
                return b""
        url = urljoin(API_ORIGIN + "/", source) if source else ""
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if parsed.scheme != "https" or not (host in AVATAR_HOSTS or host.endswith(".googleusercontent.com")):
            return b""
        try:
            with requests.get(url, timeout=12, stream=True, allow_redirects=False) as r:
                if r.status_code != 200 or not r.headers.get("Content-Type", "").lower().startswith("image/"):
                    return b""
                data = b""
                for chunk in r.iter_content(65536):
                    data += chunk
                    if len(data) > MAX_AVATAR_BYTES:
                        return b""
                return data
        except requests.RequestException:
            return b""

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
    """Conta usada pela interface inteira."""
    return _client
