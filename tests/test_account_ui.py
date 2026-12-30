"""Conta opcional na janela principal: botão de perfil, estrelas e filtro de favoritos."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtCore import QDeadlineTimer, QThread
from PySide6.QtWidgets import QApplication, QDialog

from starlight import account, catalog
from starlight.ui import account_ui, main_window


@pytest.fixture
def win(monkeypatch, tmp_path):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    client = account.AccountClient()
    monkeypatch.setattr(account, "_client", client)
    monkeypatch.setattr(client, "browser_login_available", lambda: False)
    monkeypatch.setattr(main_window.MainWindow, "_fetch_remote_images", lambda self: None)
    monkeypatch.setattr(main_window.MainWindow, "_load_project_gallery", lambda self, game: None)
    cat = catalog.parse({"schema": 1, "games": [
        {"id": "a", "name": "Jogo A", "phantasie_slug": "site-a"}, {"id": "b", "name": "Jogo B"},
    ]})
    w = main_window.MainWindow(cat)
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()


def wait(cond):
    end = QDeadlineTimer(5000)
    while not cond() and not end.hasExpired():
        QApplication.processEvents()
        QThread.msleep(5)
    assert cond()


def test_without_account_everything_is_listed(win):
    assert win.list.count() == 2
    assert not win.favorites_action.isEnabled()
    assert "opcional" in win.btn_account.toolTip()


def test_login_marks_and_filters_favorites_then_logout_resets(win, monkeypatch):
    client = win._account
    user = {"id": "1", "username": "Ana", "avatar": "", "avatar_color": "#ff0000"}

    def accept(dialog):
        client.user = user
        return QDialog.Accepted

    monkeypatch.setattr(account_ui.LoginDialog, "exec", accept)
    monkeypatch.setattr(client, "favorites", lambda: ["site-a", "fora-do-instalador"])
    monkeypatch.setattr(client, "_request", lambda *a, **k: {})
    win.btn_account.click()
    wait(lambda: win.favorites_action.isEnabled())
    assert win.favorites_action.text() == "Só favoritos (1)"
    assert win.btn_account.toolTip() == "Conta de Ana"
    assert win.list.item(0).data(main_window.ROLE_FAVORITE) and not win.list.item(1).data(main_window.ROLE_FAVORITE)

    win.favorites_action.setChecked(True)
    assert [win.list.item(i).text() for i in range(win.list.count())] == ["Jogo A"]

    win._logout()
    wait(lambda: win.list.count() == 2)
    assert not win.favorites_action.isChecked()


def test_login_dialog_shows_site_error_and_keeps_open(win, monkeypatch):
    def refuse(*_a, **_k):
        raise account.AccountError("E-mail ou senha incorretos.")

    monkeypatch.setattr(win._account, "login", refuse)
    d = account_ui.LoginDialog(win._account, win)
    d.btn_login.click()
    assert "Preencha" in d.message.text()
    d.email.setText("ana@example.com")
    d.password.setText("x")
    d.btn_login.click()
    wait(lambda: d.message.text() == "E-mail ou senha incorretos.")
    assert d.btn_login.isEnabled() and d.result() != QDialog.Accepted
    d.deleteLater()


def test_browser_button_appears_only_with_site_support_and_can_be_cancelled(win, monkeypatch):
    d = account_ui.LoginDialog(win._account, win)
    wait(lambda: d._probe.isFinished())
    assert d.btn_browser.isHidden() and d.browser_hint.isHidden() and d.or_label.isHidden()
    d.reject()

    monkeypatch.setattr(win._account, "browser_login_available", lambda: True)
    opened = []
    monkeypatch.setattr(account_ui.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    d = account_ui.LoginDialog(win._account, win)
    d.show()
    wait(lambda: not d.btn_browser.isHidden())
    assert not d.browser_hint.isHidden() and not d.or_label.isHidden()
    d.btn_browser.click()
    wait(lambda: opened)
    assert opened[0].startswith(account.API_ORIGIN + "/api/auth/installer/authorize?")
    assert d.btn_browser.text() == "CANCELAR"
    d.reject()  # fechar a janela também cancela a espera
    wait(lambda: d.isHidden())
    assert d.result() == QDialog.Rejected and win._account.user is None


def test_browser_login_success_closes_the_dialog(win, monkeypatch):
    monkeypatch.setattr(win._account, "browser_login_available", lambda: True)
    monkeypatch.setattr(win._account, "login_with_browser", lambda *_a, **_k: {"id": "1", "username": "Ana"})
    d = account_ui.LoginDialog(win._account, win)
    d.btn_browser.click()
    wait(lambda: d.result() == QDialog.Accepted)
