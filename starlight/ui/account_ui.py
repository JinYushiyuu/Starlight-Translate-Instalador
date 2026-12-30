"""Botão de perfil, janela de login e foto do usuário da conta Phantasie (opcional)."""
from __future__ import annotations

from threading import Event
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import account
from . import style
from .tasks import run_task

BROWSER_TEXT = "CONTINUAR COM A CONTA PHANTASIE"


def avatar_pixmap(user: Optional[dict], image: bytes = b"", size: int = 28) -> QPixmap:
    """Foto redonda; sem foto, a inicial na cor do perfil; sem conta, uma silhueta."""
    photo = QPixmap()
    if user and image and photo.loadFromData(image) and not photo.isNull():
        return style.rounded_icon(photo, size, size // 2)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    if user:
        color = QColor(user.get("avatar_color") or style.ACCENT)
        p.setBrush(color)
        p.drawEllipse(0, 0, size, size)
        font = QFont()
        font.setPixelSize(int(size * .5))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#111111"))
        p.drawText(out.rect(), Qt.AlignCenter, (user.get("username") or "?")[0].upper())
    else:
        p.setBrush(QColor(style.MUTED))
        head = size * .36
        p.drawEllipse(int((size - head) / 2), int(size * .14), int(head), int(head))
        p.drawChord(int(size * .16), int(size * .56), int(size * .68), int(size * .66), 0, 180 * 16)
    p.end()
    return out


class AccountButton(QPushButton):
    """Foto de perfil ao lado de Configurações."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(42, 38)
        self.setStyleSheet("padding: 0px;")
        self.setCursor(Qt.PointingHandCursor)
        self.set_user(None)

    def set_user(self, user: Optional[dict], image: bytes = b"") -> None:
        pixmap = avatar_pixmap(user, image)
        self.setIcon(QIcon(pixmap))
        self.setIconSize(pixmap.size())
        text = f"Conta de {user.get('username') or 'usuário'}" if user else "Entrar na conta Phantasie (opcional)"
        self.setToolTip(text)
        self.setAccessibleName(text)


class LoginDialog(QDialog):
    def __init__(self, client: account.AccountClient, parent=None):
        super().__init__(parent)
        self.client = client
        self.setWindowTitle("Conta Phantasie")
        self.setMinimumWidth(460)
        self._busy = self._closing = False
        self._cancel: Optional[Event] = None  # existe enquanto espera o navegador
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)

        title = QLabel("Entrar na conta Phantasie")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(title)
        intro = QLabel("O login é opcional e serve para mostrar seus favoritos do site. "
                       "Você pode baixar todas as traduções sem conta.")
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {style.MUTED};")
        root.addWidget(intro)

        card = QFrame()
        card.setObjectName("loginCard")
        card.setStyleSheet(f"QFrame#loginCard {{ background: {style.SIDEBAR}; border-radius: 6px; }}")
        form = QVBoxLayout(card)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(10)
        self.btn_browser = QPushButton(BROWSER_TEXT)
        self.btn_browser.setMinimumHeight(42)
        self.btn_browser.setAutoDefault(False)
        style.style_button(self.btn_browser, "primary")
        self.btn_browser.clicked.connect(self._browser_login)
        self.browser_hint = QLabel("Abre o site no navegador. Use esta opção se você entra com Google ou Discord.")
        self.browser_hint.setWordWrap(True)
        self.browser_hint.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        self.or_label = QLabel("ou entre com e-mail e senha")
        self.or_label.setAlignment(Qt.AlignCenter)
        self.or_label.setStyleSheet(f"color: {style.MUTED};")
        for widget in (self.btn_browser, self.browser_hint, self.or_label):
            widget.hide()  # só aparece quando o site confirma que aceita
            form.addWidget(widget)
        self.email = QLineEdit()
        self.email.setPlaceholderText("E-mail")
        self.email.setAccessibleName("E-mail")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Senha")
        self.password.setAccessibleName("Senha")
        self.password.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("Continuar conectado neste computador")
        self.remember.setChecked(True)
        self.remember.setToolTip("Guarda só a sessão, nunca a senha.")
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        self.message.setStyleSheet(f"color: {style.ACCENT};")
        self.message.hide()
        self.btn_login = QPushButton("ENTRAR")
        self.btn_login.setMinimumHeight(38)
        self.btn_login.setDefault(True)
        style.style_button(self.btn_login, "primary")
        self.btn_login.clicked.connect(self._login)
        for widget in (self.email, self.password, self.remember, self.message, self.btn_login):
            form.addWidget(widget)
        root.addWidget(card)

        row = QHBoxLayout()
        self.btn_site = QPushButton("Criar conta ou recuperar senha no site")
        self.btn_site.setAutoDefault(False)
        self.btn_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(account.API_ORIGIN)))
        row.addWidget(self.btn_site, 1)
        root.addLayout(row)
        self._probe = run_task(lambda _emit: client.browser_login_available(), self._show_browser_login)

    def done(self, result: int) -> None:
        self._probe.cb_done = None  # resposta atrasada não mexe numa janela fechada
        super().done(result)

    def _show_browser_login(self, available: bool) -> None:
        for widget in (self.btn_browser, self.browser_hint, self.or_label):
            widget.setVisible(available)
        if available:
            style.style_button(self.btn_login, "secondary")
        self.adjustSize()

    def _browser_login(self) -> None:
        if self._cancel:
            self._cancel.set()
            self.btn_browser.setEnabled(False)
            return
        cancel = self._cancel = Event()
        self._set_busy(True)
        self.btn_login.setText("ENTRAR")
        self.btn_browser.setText("CANCELAR")
        self.btn_browser.setEnabled(True)
        self._say("Aguardando você entrar pelo navegador...")
        remember = self.remember.isChecked()

        def finish(text: str) -> None:
            self._cancel = None
            self.btn_browser.setText(BROWSER_TEXT)
            self._set_busy(False)
            self._say(text)
            if self._closing:
                self.reject()

        def open_url(url: str) -> None:
            if not QDesktopServices.openUrl(QUrl(url)):
                cancel.failed = True
                cancel.set()

        def done(user) -> None:
            if user:
                finish("")
                self.accept()
            elif getattr(cancel, "failed", False):
                finish("Não foi possível abrir o navegador.")
            else:
                finish("" if cancel.is_set() else "O site não confirmou a sessão. Tente de novo.")

        def fail(error) -> None:
            finish(str(error) if isinstance(error, account.AccountError) else "Não foi possível entrar agora.")

        run_task(
            lambda emit: self.client.login_with_browser(emit, cancel.is_set, remember=remember),
            done, fail, open_url,
        )

    def _say(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _login(self) -> None:
        email, password = self.email.text().strip(), self.password.text()
        if not email or not password:
            self._say("Preencha o e-mail e a senha.")
            return
        self._set_busy(True)
        self._say("")
        remember = self.remember.isChecked()

        def done(user) -> None:
            self.password.clear()
            self._set_busy(False)
            if user:
                self.accept()
            else:
                self._say("O site não confirmou a sessão. Tente de novo.")

        def fail(error) -> None:
            self._set_busy(False)
            self._say(str(error) if isinstance(error, account.AccountError) else "Não foi possível entrar agora.")

        run_task(lambda _emit: self.client.login(email, password, remember=remember), done, fail)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.btn_login.setText("ENTRANDO..." if busy else "ENTRAR")
        for widget in (self.email, self.password, self.remember, self.btn_login, self.btn_browser):
            widget.setEnabled(not busy)

    def reject(self) -> None:
        if self._cancel:  # esperando o navegador: cancela e fecha assim que a espera terminar
            self._closing = True
            self._cancel.set()
        elif not self._busy:  # espera a resposta para não perder o resultado
            super().reject()
