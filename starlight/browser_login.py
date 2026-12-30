"""Login pelo navegador: o site autentica e devolve um código de uso único ao instalador.

O código chega por http://127.0.0.1:<porta>/callback e só vale junto do `verifier` (PKCE),
que nunca sai deste processo antes da troca. O contrato com o site está em docs/LOGIN-NAVEGADOR.md.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable, Optional
from urllib.parse import parse_qs, urlencode, urlparse

WAIT_SECONDS = 300
PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Phantasie Translate</title>
<body style="background:#0d0d0f;color:#fff;font-family:sans-serif;text-align:center;padding-top:18vh">
<h1 style="color:#ffd400">{title}</h1><p>Pode fechar esta aba e voltar ao instalador.</p></body></html>"""


class BrowserLogin:
    """Uma tentativa de login. Use com `with`, para sempre liberar a porta."""

    def __init__(self) -> None:
        self.state = secrets.token_urlsafe(32)
        self.verifier = secrets.token_urlsafe(48)
        self.result: Optional[dict] = None
        attempt = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 5  # conexão aberta e muda não pode travar a espera

            def do_GET(self) -> None:
                url = urlparse(self.path)
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                valid = (
                    url.path == "/callback"
                    and self.headers.get("Host") == f"127.0.0.1:{attempt.port}"
                    and hmac.compare_digest(query.get("state", "").encode(), attempt.state.encode())
                    and bool(query.get("code") or query.get("error"))
                )
                if not valid:
                    self.send_error(404)
                    return
                attempt.result = query
                title = "Login cancelado" if query.get("error") else "Login recebido"
                body = PAGE.format(title=title).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args) -> None:
                pass  # o endereço contém o código; nunca registrar

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._server.timeout = 0.3
        self.port = self._server.server_port

    def __enter__(self) -> "BrowserLogin":
        return self

    def __exit__(self, *_exc) -> None:
        self._server.server_close()

    def url(self, origin: str) -> str:
        digest = hashlib.sha256(self.verifier.encode("ascii")).digest()
        return f"{origin}/api/auth/installer/authorize?" + urlencode({
            "port": self.port,
            "state": self.state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"),
        })

    def wait(self, cancelled: Callable[[], bool], seconds: float = WAIT_SECONDS) -> Optional[dict]:
        """Resposta do site, ou None se o usuário cancelou aqui ou o tempo acabou."""
        end = time.monotonic() + seconds
        while self.result is None and not cancelled() and time.monotonic() < end:
            self._server.handle_request()
        return None if cancelled() else self.result
