import json
import os

import pytest

from starlight import account, state


class Response:
    def __init__(self, status=200, data=None, content_type="application/json"):
        self.status_code = status
        self.ok = 200 <= status < 300
        self.headers = {"Content-Type": content_type}
        self._data = data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


def test_login_refreshes_remote_identity_without_caching_extra_fields(monkeypatch):
    client = account.AccountClient()
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if method == "POST":
            return Response(data={"ok": True})
        return Response(data={"user": {
            "id": 42, "username": "Ana", "email": "ana@example.com",
            "role": "editor", "accessToken": "must-not-be-cached",
        }})

    monkeypatch.setattr(client._http, "request", request)
    user = client.login("ana@example.com", "secret-value")

    assert calls[0][0:2] == ("POST", f"{account.API_ORIGIN}/api/auth/login")
    assert calls[0][2]["json"] == {"email": "ana@example.com", "password": "secret-value"}
    assert calls[0][2]["allow_redirects"] is False
    assert calls[1][0:2] == ("GET", f"{account.API_ORIGIN}/api/auth/session")
    assert calls[1][2]["headers"]["Cache-Control"] == "no-store"
    assert user == {
        "id": "42", "username": "Ana", "email": "ana@example.com", "role": "editor",
        "avatar": "", "avatar_color": "",
    }


def test_register_contract_and_restricted_oauth_providers(monkeypatch):
    client = account.AccountClient()
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return Response(data={"user": {"id": "new-user", "role": "usuario"}})

    monkeypatch.setattr(client._http, "request", request)
    assert client.register("Ana", "ana@example.com", "pass")["role"] == "usuario"
    assert calls[0][0:2] == ("POST", f"{account.API_ORIGIN}/api/auth/register")
    assert calls[0][2]["json"] == {
        "username": "Ana", "email": "ana@example.com", "password": "pass",
    }
    assert account.AccountClient.oauth_url("google") == (
        f"{account.API_ORIGIN}/api/auth/oauth/google?intent=login"
    )
    with pytest.raises(ValueError):
        account.AccountClient.oauth_url("unknown")


def test_favorites_use_published_http_contract(monkeypatch):
    client = account.AccountClient()
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return Response(data={"favorites": ["persona-5", "atelier-ryza"]})

    monkeypatch.setattr(client._http, "request", request)
    assert client.favorites() == ["persona-5", "atelier-ryza"]
    assert client.add_favorite("new-game") == ["persona-5", "atelier-ryza"]
    assert client.remove_favorite("old-game") == ["persona-5", "atelier-ryza"]
    assert client.import_favorites(["new-game"]) == ["persona-5", "atelier-ryza"]

    assert [(method, url.rsplit("/", 1)[-1]) for method, url, _ in calls] == [
        ("GET", "favorites"), ("POST", "favorites"),
        ("DELETE", "favorites"), ("PUT", "favorites"),
    ]
    assert calls[0][2]["headers"]["Cache-Control"] == "no-store"
    assert calls[1][2]["json"] == {"contentId": "new-game"}
    assert calls[2][2]["params"] == {"contentId": "old-game"}
    assert calls[3][2]["json"] == {"favorites": ["new-game"]}


def test_account_api_rejects_non_json_and_expired_session(monkeypatch):
    client = account.AccountClient()
    monkeypatch.setattr(
        client._http, "request",
        lambda *args, **kwargs: Response(status=200, data={}, content_type="text/html"),
    )
    with pytest.raises(account.AccountError, match="resposta inválida"):
        client.refresh_session()

    monkeypatch.setattr(
        client._http, "request",
        lambda *args, **kwargs: Response(status=401, data={"error": "expired"}),
    )
    client.user = {"id": "1"}
    with pytest.raises(account.AccountError, match="Sessão inválida"):
        client.favorites()
    assert client.user is None


def test_local_favorites_store_only_content_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_local_favorites([" game-a ", "", "game-a", 42])
    assert state.load_local_favorites() == ["game-a"]
    assert json.loads((tmp_path / "local_favorites.json").read_text(encoding="utf-8")) == ["game-a"]


def _client_with(monkeypatch, handler):
    client = account.AccountClient()
    monkeypatch.setattr(client._http, "request", handler)
    return client


def test_remembered_session_keeps_cookie_but_never_password(tmp_path, monkeypatch):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    user = {"user": {"id": 1, "username": "Ana"}}

    def request(method, url, **_kw):
        if url.endswith("/login"):
            client._http.cookies.set("sess", "abc", domain="www.phantasietranslate.com.br", path="/", secure=True)
        return Response(data=user)

    client = _client_with(monkeypatch, request)
    client.login("ana@example.com", "senha-secreta")
    assert not client.has_saved_session()  # só guarda se a pessoa marcar

    client.login("ana@example.com", "senha-secreta", remember=True)
    saved = tmp_path / account.SESSION_FILE
    assert "abc" in saved.read_text() and "senha-secreta" not in saved.read_text()
    if os.name != "nt":
        assert saved.stat().st_mode & 0o777 == 0o600

    again = _client_with(monkeypatch, lambda *a, **k: Response(data=user))
    assert again.restore()["username"] == "Ana"
    assert again._http.cookies.get("sess") == "abc"


def test_restore_offline_keeps_file_and_expired_removes_it(tmp_path, monkeypatch):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    saved = tmp_path / account.SESSION_FILE
    saved.write_text("[]")

    def offline(*_a, **_k):
        raise account.requests.ConnectionError()

    with pytest.raises(account.AccountError):
        _client_with(monkeypatch, offline).restore()
    assert saved.exists()
    assert _client_with(monkeypatch, lambda *a, **k: Response(data={"user": None})).restore() is None
    assert not saved.exists()


def test_logout_clears_this_computer_even_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    (tmp_path / account.SESSION_FILE).write_text("[]")

    def offline(*_a, **_k):
        raise account.requests.ConnectionError()

    client = _client_with(monkeypatch, offline)
    client.user = {"id": "1"}
    with pytest.raises(account.AccountError):
        client.logout()
    assert client.user is None and not client.has_saved_session()


def test_avatar_accepts_embedded_image_and_blocks_unknown_hosts(monkeypatch):
    client = account.AccountClient()
    monkeypatch.setattr(account.requests, "get", lambda *a, **k: pytest.fail("não deveria baixar"))
    client.user = {"avatar": "data:image/png;base64,aGk="}
    assert client.avatar_bytes() == b"hi"
    for bad in ("", "http://cdn.discordapp.com/a.png", "https://evil.example/a.png", "data:image/png;base64,###"):
        client.user = {"avatar": bad}
        assert client.avatar_bytes() == b""


def test_favorites_match_site_ids():
    assert account.is_favorite("atelier-ryza-1", "ryza-site", ["ryza-site"])
    assert account.is_favorite("persona-5-royal", "", ["persona5-royal"])
    assert account.is_favorite("nukitashi", "", ["nukitashi"])
    assert not account.is_favorite("nukitashi", "", ["", "outro"])


def _browser(monkeypatch, client, reply, tokens):
    """Navegador e site falsos: respondem ao endereço que o instalador abriu."""
    import threading
    import urllib.request
    from urllib.parse import parse_qs, urlparse

    def request(method, url, **kwargs):
        if url.endswith("/installer/token"):
            tokens.append(kwargs["json"])
        return Response(data={"user": {"id": "1", "username": "Ana"}})

    monkeypatch.setattr(client._http, "request", request)
    opened = []

    def open_url(url):
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        opened.append(query)

        def visit():
            for path in reply(query):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{query['port']}{path}", timeout=5).read()
                except urllib.error.HTTPError as e:
                    assert e.code == 404

        threading.Thread(target=visit, daemon=True).start()

    return open_url, opened


def test_browser_login_ignores_wrong_state_and_proves_the_challenge(monkeypatch, tmp_path):
    import base64
    import hashlib

    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    client, tokens = account.AccountClient(), []
    open_url, opened = _browser(monkeypatch, client, lambda q: [
        "/callback?code=forjado&state=errado", f"/callback?code=certo&state={q['state']}",
    ], tokens)
    assert client.login_with_browser(open_url, lambda: False)["username"] == "Ana"
    assert [t["code"] for t in tokens] == ["certo"]
    digest = hashlib.sha256(tokens[0]["code_verifier"].encode()).digest()
    assert opened[0]["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert tokens[0]["code_verifier"] not in opened[0].values()


def test_browser_login_refused_on_site_or_cancelled_never_asks_for_a_session(monkeypatch, tmp_path):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    client, tokens = account.AccountClient(), []
    open_url, _ = _browser(monkeypatch, client, lambda q: [f"/callback?error=cancelled&state={q['state']}"], tokens)
    with pytest.raises(account.AccountError, match="cancelado"):
        client.login_with_browser(open_url, lambda: False)
    assert client.login_with_browser(lambda _url: None, lambda: True) is None
    assert tokens == [] and client.user is None


@pytest.mark.parametrize("response, expected", [
    (Response(data={"available": True}), True),
    (Response(data={"available": "sim"}), False),
    (Response(404, {"error": "x"}), False),
    (Response(data=ValueError()), False),
])
def test_browser_login_only_offered_when_site_supports_it(monkeypatch, response, expected):
    monkeypatch.setattr(account.requests, "get", lambda *_a, **_k: response)
    assert account.AccountClient.browser_login_available() is expected
