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
    assert user == {"id": "42", "username": "Ana", "email": "ana@example.com", "role": "editor"}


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


def test_settings_account_section_is_first_and_role_is_display_only(monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from starlight.ui.dialogs import SettingsDialog

    app = qt.QApplication.instance() or qt.QApplication([])
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()
    assert dialog.sections.item(0).text() == "Conta"
    assert dialog.sections.item(1).text() == "Geral"

    dialog._update_account_display({"id": "u1", "username": "Ana", "email": "a@b", "role": "administrador"})
    assert dialog.account_role.text() == "Papel informado pelo servidor: Administrador"
    dialog._update_account_display({"id": "u2", "username": "Bia", "email": "b@b", "role": "unknown"})
    assert dialog.account_role.text() == "Papel informado pelo servidor: Usuário Comum"
    dialog.close()
    del app
