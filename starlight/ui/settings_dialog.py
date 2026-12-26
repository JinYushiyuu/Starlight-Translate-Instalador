"""Settings pages for Phantasie Translate account and preferences."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea,
    QMessageBox, QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __version__, account, app_config, paths, state
from . import style
from .tasks import run_task
class SettingsDialog(QDialog):
    SOCIAL_LINKS = (
        ("Discord", "https://discord.gg/AbMZt5HyFD"),
        ("X", "https://twitter.com/PhantasieT"),
        ("Facebook", "https://www.facebook.com/phantasietranslate"),
        ("YouTube", "https://www.youtube.com/@PhantasieTranslate"),
    )

    def __init__(self, parent=None, catalog_info: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.setMinimumSize(800, 600)
        self._account = account.get_client()
        self._busy = False
        self._catalog_info = catalog_info

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)
        body = QHBoxLayout()
        body.setSpacing(12)
        self.sections = QListWidget()
        self.sections.setObjectName("settingsSections")
        self.sections.setAccessibleName("Seções de configurações")
        self.sections.setFixedWidth(155)
        for section in ("Conta", "Geral", "Aparência", "Acessibilidade"):
            self.sections.addItem(section)
        body.addWidget(self.sections)
        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        root.addLayout(body, 1)
        self.account_page = self._build_account_page()
        self.general_page = self._build_general_page()
        self.appearance_page = self._build_appearance_page()
        self.accessibility_page = self._build_accessibility_page()
        for page in (
            self.account_page, self.general_page,
            self.appearance_page, self.accessibility_page,
        ):
            self.pages.addWidget(page)
        self.sections.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.sections.setCurrentRow(0)

        footer = QFrame()
        footer.setStyleSheet(f"QFrame {{ border-top: 1px solid {style.CARD_HOVER}; }}")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(4, 10, 4, 0)
        self.brand_avatar = QLabel()
        self.brand_avatar.setFixedSize(38, 38)
        self.brand_avatar.setAccessibleName("Logo Phantasie")
        logo_path = paths.resource("img/icon-app/Phantasie.png")
        logo = QPixmap(str(logo_path)) if logo_path.exists() else QPixmap()
        if not logo.isNull():
            self.brand_avatar.setPixmap(logo.scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.brand_avatar.setText("P")
            self.brand_avatar.setStyleSheet(f"color: {style.ACCENT}; font-size: 20px; font-weight: 700;")
        footer_layout.addWidget(self.brand_avatar)
        self.footer_info = QLabel(
            f"Phantasie Translate • v{__version__}\nCache local: {self._catalog_info or 'disponível offline'}"
        )
        self.footer_info.setWordWrap(True)
        self.footer_info.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        footer_layout.addWidget(self.footer_info, 1)
        self.save_button = QPushButton("SALVAR")
        self.save_button.setMinimumSize(120, 40)
        style.style_button(self.save_button, "primary")
        self.save_button.clicked.connect(self._save)
        footer_layout.addWidget(self.save_button)
        root.addWidget(footer)

        self._update_account_display(self._account.user)
        style.apply_settings(state.load_settings(), QApplication.instance())

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Selecione a pasta para downloads", self.edit.text())
        if d:
            self.edit.setText(d)

    def _build_general_page(self) -> QWidget:
        s = state.load_settings()
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        t = QLabel("Pasta de downloads")
        t.setStyleSheet("font-size: 15px; font-weight: 700;")
        root.addWidget(t)
        obs = QLabel("O .zip baixado é apagado depois que a tradução é instalada.")
        obs.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        root.addWidget(obs)

        row = QHBoxLayout()
        self.edit = QLineEdit(str(state.download_dir()))
        self.edit.setAccessibleName("Pasta de downloads")
        btn = QPushButton("SELECIONAR")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("Selecionar pasta de downloads")
        btn.setAccessibleName("Selecionar pasta de downloads")
        btn.clicked.connect(self._browse)
        row.addWidget(self.edit, 1)
        row.addWidget(btn)
        root.addLayout(row)

        self.chk_tr = QCheckBox("Avisar quando houver atualização das traduções instaladas")
        self.chk_tr.setChecked(bool(s.get("check_translation_updates", True)))
        self.chk_in = QCheckBox("Verificar atualizações do instalador ao abrir")
        self.chk_in.setChecked(bool(s.get("check_installer_updates", True)))
        root.addWidget(self.chk_tr)
        root.addWidget(self.chk_in)

        if not app_config.is_configured():
            warn = QLabel("⚠ Os endereços do GitHub ainda não foram configurados (starlight/app_config.py): "
                          "usando só o catálogo que vem dentro do instalador.")
            warn.setStyleSheet("color: #f1c40f; font-size: 11px;")
            warn.setWordWrap(True)
            root.addWidget(warn)
        root.addStretch(1)
        return page

    def _build_appearance_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)
        heading = QLabel("Aparência")
        heading.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(heading)
        description = QLabel("Personalize o tema e a legibilidade sem alterar os recursos do instalador.")
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {style.MUTED};")
        root.addWidget(description)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(14)
        self.theme_combo = QComboBox()
        for label, value in (
            ("Claro", "light"),
            ("Escuro", "dark"),
            ("Phantasie", "phantasie"),
        ):
            self.theme_combo.addItem(label, value)
        self.theme_combo.setAccessibleName("Tema visual")
        theme_index = self.theme_combo.findData(state.load_settings().get("theme", "phantasie"))
        self.theme_combo.setCurrentIndex(
            theme_index if theme_index >= 0 else self.theme_combo.findData("phantasie")
        )
        form.addRow("Tema", self.theme_combo)

        text_row = QHBoxLayout()
        self.text_scale = QSlider(Qt.Horizontal)
        self.text_scale.setRange(80, 150)
        self.text_scale.setValue(style._setting_int(state.load_settings(), "text_scale", 100, 80, 150))
        self.text_scale.setAccessibleName("Tamanho do texto")
        self.text_scale_value = QLabel(f"{self.text_scale.value()}%")
        self.text_scale.valueChanged.connect(lambda value: self.text_scale_value.setText(f"{value}%"))
        text_row.addWidget(self.text_scale, 1)
        text_row.addWidget(self.text_scale_value)
        form.addRow("Tamanho do texto", text_row)
        root.addLayout(form)

        self.underline_links = QCheckBox("Sublinhar links")
        self.underline_links.setChecked(bool(state.load_settings().get("underline_links", False)))
        root.addWidget(self.underline_links)
        self.preference_status = QLabel("As alterações de aparência são aplicadas imediatamente.")
        self.preference_status.setWordWrap(True)
        self.preference_status.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        root.addWidget(self.preference_status)
        root.addStretch(1)

        self.theme_combo.currentIndexChanged.connect(self._save_preferences)
        self.text_scale.valueChanged.connect(self._save_preferences)
        self.underline_links.toggled.connect(self._save_preferences)
        return page

    def _build_accessibility_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)
        heading = QLabel("Acessibilidade")
        heading.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(heading)
        description = QLabel("Ajustes de leitura, contraste e movimento são salvos neste dispositivo.")
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {style.MUTED};")
        root.addWidget(description)
        settings = state.load_settings()

        density = QHBoxLayout()
        density_label = QLabel("Densidade da interface")
        self.density_combo = QComboBox()
        for label, value in (
            ("Compacta", "compact"),
            ("Confortável", "comfortable"),
            ("Espaçosa", "spacious"),
        ):
            self.density_combo.addItem(label, value)
        self.density_combo.setAccessibleName("Densidade da interface")
        density_index = self.density_combo.findData(settings.get("ui_density", "comfortable"))
        self.density_combo.setCurrentIndex(
            density_index if density_index >= 0 else self.density_combo.findData("comfortable")
        )
        density.addWidget(density_label)
        density.addWidget(self.density_combo, 1)
        root.addLayout(density)

        self.saturation, self.saturation_value = self._accessibility_slider(
            root, "Saturação", 0, 200, style._setting_int(settings, "saturation", 100, 0, 200)
        )
        self.contrast, self.contrast_value = self._accessibility_slider(
            root, "Contraste", 50, 150, style._setting_int(settings, "contrast", 100, 50, 150)
        )
        self.reduce_motion = QCheckBox("Reduzir movimento e animações")
        self.reduce_motion.setChecked(bool(settings.get("reduce_motion", False)))
        root.addWidget(self.reduce_motion)
        root.addStretch(1)

        self.density_combo.currentIndexChanged.connect(self._save_preferences)
        self.saturation.valueChanged.connect(self._save_preferences)
        self.contrast.valueChanged.connect(self._save_preferences)
        self.reduce_motion.toggled.connect(self._save_preferences)
        return page

    @staticmethod
    def _accessibility_slider(parent_layout, title: str, minimum: int, maximum: int, value: int):
        row = QHBoxLayout()
        label = QLabel(title)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(max(minimum, min(maximum, value)))
        slider.setAccessibleName(title)
        value_label = QLabel(f"{slider.value()}%")
        slider.valueChanged.connect(lambda current: value_label.setText(f"{current}%"))
        row.addWidget(label)
        row.addWidget(slider, 1)
        row.addWidget(value_label)
        parent_layout.addLayout(row)
        return slider, value_label

    def _save_preferences(self, *_args) -> None:
        settings = state.load_settings()
        settings.update({
            "theme": self.theme_combo.currentData() or "phantasie",
            "text_scale": self.text_scale.value(),
            "underline_links": self.underline_links.isChecked(),
            "ui_density": self.density_combo.currentData() or "comfortable",
            "saturation": self.saturation.value(),
            "contrast": self.contrast.value(),
            "reduce_motion": self.reduce_motion.isChecked(),
        })
        style.apply_settings(settings, QApplication.instance())
        try:
            state.save_settings(settings)
        except OSError as exc:
            self.preference_status.setText(f"Não foi possível salvar as preferências: {exc}")
            self.preference_status.setStyleSheet(f"color: {style.RED};")

    def _section(self, title: str, description: str = "") -> tuple[QFrame, QVBoxLayout]:
        box = QFrame()
        box.setStyleSheet(f"QFrame {{ background: {style.SIDEBAR}; border-radius: 6px; }}")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setStyleSheet("font-weight: 700; font-size: 14px;")
        layout.addWidget(heading)
        if description:
            text = QLabel(description)
            text.setWordWrap(True)
            text.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
            layout.addWidget(text)
        return box, layout

    def _build_account_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        heading = QLabel("Conta")
        heading.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(heading)
        notice = QLabel(
            "A conta usa exclusivamente a API oficial do Phantasie Translate. "
            "É necessária conexão; a sessão e os cookies ficam apenas na memória do instalador."
        )
        notice.setWordWrap(True)
        notice.setStyleSheet(f"color: {style.MUTED};")
        root.addWidget(notice)

        box, layout = self._section("Sessão")
        self.account_status = QLabel("Desconectado. Atualize a sessão ou entre com sua conta.")
        self.account_status.setTextFormat(Qt.PlainText)
        self.account_status.setWordWrap(True)
        self.account_identity = QLabel("")
        self.account_identity.setTextFormat(Qt.PlainText)
        self.account_identity.setWordWrap(True)
        self.account_role = QLabel("")
        self.account_role.setTextFormat(Qt.PlainText)
        self.account_role.setStyleSheet(f"color: {style.CYAN}; font-weight: 700;")
        layout.addWidget(self.account_status)
        layout.addWidget(self.account_identity)
        layout.addWidget(self.account_role)

        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("Nome de usuário")
        self.username_edit.setAccessibleName("Nome de usuário para cadastro")
        self.username_edit.hide()
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("E-mail")
        self.email_edit.setAccessibleName("E-mail da conta")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Senha")
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setAccessibleName("Senha da conta")
        layout.addWidget(self.username_edit)
        layout.addWidget(self.email_edit)
        layout.addWidget(self.password_edit)
        auth_row = QHBoxLayout()
        self.submit_auth = QPushButton("ENTRAR")
        self.submit_auth.clicked.connect(self._submit_auth)
        self.toggle_register = QPushButton("Criar uma conta")
        self.toggle_register.clicked.connect(self._toggle_register)
        auth_row.addWidget(self.submit_auth)
        auth_row.addWidget(self.toggle_register)
        layout.addLayout(auth_row)

        session_row = QHBoxLayout()
        self.refresh_session = QPushButton("Atualizar sessão")
        self.refresh_session.clicked.connect(self._refresh_session)
        self.logout_button = QPushButton("Sair")
        self.logout_button.clicked.connect(self._logout)
        session_row.addWidget(self.refresh_session)
        session_row.addWidget(self.logout_button)
        session_row.addStretch(1)
        layout.addLayout(session_row)
        self.session_box = box
        root.addWidget(box)

        social, social_layout = self._section(
            "Conecte-se conosco",
            "Os links sociais abrem no navegador padrão. Entrar com Google ou Discord abre o OAuth oficial do site.",
        )
        social_row = QHBoxLayout()
        for name, url in self.SOCIAL_LINKS:
            button = QPushButton(name)
            button.setToolTip(f"Abrir {name} oficial em uma página externa")
            button.setAccessibleName(f"Abrir {name} oficial")
            button.clicked.connect(lambda _checked=False, target=url: self._open_external(target))
            social_row.addWidget(button)
        social_layout.addLayout(social_row)
        oauth_row = QHBoxLayout()
        for provider in account.OAUTH_PROVIDERS:
            button = QPushButton(f"Entrar com {provider.title()}")
            button.setToolTip(f"Abrir autenticação oficial do site com {provider.title()}")
            button.clicked.connect(lambda _checked=False, name=provider: self._open_oauth(name))
            oauth_row.addWidget(button)
        social_layout.addLayout(oauth_row)
        root.addWidget(social)

        favorites, fav_layout = self._section(
            "Favoritos sincronizados",
            "A sincronização exige login e a API oficial. Os IDs são enviados como contentId; "
            "o instalador não presume que IDs de catálogos diferentes sejam equivalentes.",
        )
        self.open_site_favorites = QPushButton("Abrir favoritos no site")
        self.open_site_favorites.setToolTip("Abrir https://www.phantasietranslate.com.br/favoritos no navegador")
        self.open_site_favorites.clicked.connect(
            lambda: self._open_external("https://www.phantasietranslate.com.br/favoritos")
        )
        fav_layout.addWidget(self.open_site_favorites)
        local_title = QLabel("Favoritos locais para importar")
        local_title.setStyleSheet("font-weight: 600;")
        fav_layout.addWidget(local_title)
        local_row = QHBoxLayout()
        self.local_favorite_edit = QLineEdit()
        self.local_favorite_edit.setPlaceholderText("ID de conteúdo do site")
        self.local_favorite_edit.setAccessibleName("ID de conteúdo para favorito local")
        self.local_favorite_add = QPushButton("Adicionar ID local")
        self.local_favorite_add.clicked.connect(self._add_local_favorite)
        local_row.addWidget(self.local_favorite_edit, 1)
        local_row.addWidget(self.local_favorite_add)
        fav_layout.addLayout(local_row)
        self.local_favorites = QListWidget()
        self.local_favorites.setAccessibleName("Favoritos locais a importar")
        self.local_favorites.setMaximumHeight(90)
        fav_layout.addWidget(self.local_favorites)
        local_actions = QHBoxLayout()
        self.local_favorite_remove = QPushButton("Remover selecionado")
        self.local_favorite_remove.clicked.connect(self._remove_local_favorite)
        self.import_local_favorites = QPushButton("Importar lista local para a conta")
        self.import_local_favorites.clicked.connect(self._import_local_favorites)
        local_actions.addWidget(self.local_favorite_remove)
        local_actions.addWidget(self.import_local_favorites)
        fav_layout.addLayout(local_actions)

        remote_title = QLabel("Favoritos da conta")
        remote_title.setStyleSheet("font-weight: 600;")
        fav_layout.addWidget(remote_title)
        self.remote_favorites = QListWidget()
        self.remote_favorites.setAccessibleName("Favoritos sincronizados da conta")
        self.remote_favorites.setMaximumHeight(110)
        fav_layout.addWidget(self.remote_favorites)
        remote_row = QHBoxLayout()
        self.sync_favorites = QPushButton("Sincronizar (GET)")
        self.sync_favorites.clicked.connect(self._sync_favorites)
        self.remote_favorite_edit = QLineEdit()
        self.remote_favorite_edit.setPlaceholderText("contentId para adicionar")
        self.remote_favorite_edit.setAccessibleName("ID de conteúdo para adicionar à conta")
        self.add_remote_favorite = QPushButton("Adicionar")
        self.add_remote_favorite.clicked.connect(self._add_remote_favorite)
        self.remove_remote_favorite = QPushButton("Remover selecionado")
        self.remove_remote_favorite.clicked.connect(self._remove_remote_favorite)
        remote_row.addWidget(self.sync_favorites)
        remote_row.addWidget(self.remote_favorite_edit, 1)
        remote_row.addWidget(self.add_remote_favorite)
        remote_row.addWidget(self.remove_remote_favorite)
        fav_layout.addLayout(remote_row)
        self.favorite_status = QLabel("Nenhuma sincronização nesta sessão.")
        self.favorite_status.setTextFormat(Qt.PlainText)
        self.favorite_status.setWordWrap(True)
        self.favorite_status.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        fav_layout.addWidget(self.favorite_status)
        root.addWidget(favorites)
        root.addStretch(1)

        self._populate_local_favorites()
        return page

    def _update_account_display(self, user: Optional[dict]) -> None:
        connected = bool(user)
        self.account_status.setText("Conectado à conta remota." if connected else "Desconectado.")
        self.account_identity.setText(
            f"{user.get('username') or user.get('email')}\n{user.get('email')}" if connected else ""
        )
        role = (user.get("role") or "").strip().lower() if connected else ""
        role_name = {"administrador": "Administrador", "editor": "Editor"}.get(role, "Usuário Comum")
        self.account_role.setText(f"Papel informado pelo servidor: {role_name}" if connected else "")
        role_color = {"administrador": style.ORANGE, "editor": style.CYAN}.get(role, style.MUTED)
        self.account_role.setStyleSheet(f"color: {role_color}; font-weight: 700;")
        for widget in (
            self.username_edit, self.email_edit, self.password_edit,
            self.submit_auth, self.toggle_register,
        ):
            widget.setVisible(not connected and (widget is not self.username_edit or self._register_mode))
        self.refresh_session.setVisible(not connected)
        self.logout_button.setVisible(connected)

    @property
    def _register_mode(self) -> bool:
        return getattr(self, "__register_mode", False)

    @_register_mode.setter
    def _register_mode(self, value: bool) -> None:
        self.__register_mode = value

    def _toggle_register(self) -> None:
        self._register_mode = not self._register_mode
        self.username_edit.setVisible(self._register_mode)
        self.submit_auth.setText("CRIAR CONTA" if self._register_mode else "ENTRAR")
        self.toggle_register.setText("Já tenho uma conta" if self._register_mode else "Criar uma conta")

    def _set_account_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in (
            self.submit_auth, self.refresh_session, self.logout_button,
            self.sync_favorites, self.add_remote_favorite, self.remove_remote_favorite,
            self.import_local_favorites, self.local_favorite_add, self.local_favorite_remove,
        ):
            button.setEnabled(not busy)

    def _run_account_task(self, work, done, *, clear_password=False) -> None:
        if self._busy:
            return
        self._set_account_busy(True)

        def on_done(result):
            self._set_account_busy(False)
            if clear_password:
                self.password_edit.clear()
            done(result)

        def on_fail(error):
            self._set_account_busy(False)
            if clear_password:
                self.password_edit.clear()
            self.account_status.setText(str(error))
            self.account_status.setStyleSheet(f"color: {style.ORANGE};")
            self._update_account_display(self._account.user)
            self.account_status.setText(str(error))

        run_task(work, on_done=on_done, on_fail=on_fail)

    def _submit_auth(self) -> None:
        email = self.email_edit.text().strip()
        password = self.password_edit.text()
        username = self.username_edit.text().strip()
        if not email or not password or (self._register_mode and not username):
            self.account_status.setText("Informe e-mail, senha e, no cadastro, nome de usuário.")
            return

        def work(_emit):
            if self._register_mode:
                return self._account.register(username, email, password)
            return self._account.login(email, password)

        def done(user):
            self._update_account_display(user)
            self.account_status.setStyleSheet("")
            if user:
                self._sync_favorites()

        self._run_account_task(work, done, clear_password=True)

    def _refresh_session(self) -> None:
        def done(user):
            self._update_account_display(user)
            self.account_status.setStyleSheet("")
            if user:
                self._sync_favorites()
        self._run_account_task(lambda _emit: self._account.refresh_session(), done)

    def _logout(self) -> None:
        def done(_):
            self.remote_favorites.clear()
            self._update_account_display(None)
            self.account_status.setStyleSheet("")
            self.favorite_status.setText("Sessão encerrada.")
        self._run_account_task(lambda _emit: self._account.logout(), done)

    def _sync_favorites(self) -> None:
        def done(values):
            self.remote_favorites.clear()
            for content_id in values:
                self.remote_favorites.addItem(content_id)
            self.favorite_status.setText(f"{len(values)} favorito(s) recebidos da conta.")
        self._run_account_task(lambda _emit: self._account.favorites(), done)

    @staticmethod
    def _valid_content_id(value: str) -> str:
        value = value.strip()
        return value if value and len(value) <= 200 else ""

    def _add_remote_favorite(self) -> None:
        content_id = self._valid_content_id(self.remote_favorite_edit.text())
        if not content_id:
            self.favorite_status.setText("Informe um contentId válido.")
            return
        self._run_account_task(
            lambda _emit: self._account.add_favorite(content_id),
            lambda values: self._show_remote_favorites(values, f"Favorito adicionado: {content_id}"),
        )

    def _remove_remote_favorite(self) -> None:
        item = self.remote_favorites.currentItem()
        if not item:
            self.favorite_status.setText("Selecione um favorito da conta para remover.")
            return
        content_id = item.text()
        self._run_account_task(
            lambda _emit: self._account.remove_favorite(content_id),
            lambda values: self._show_remote_favorites(values, f"Favorito removido: {content_id}"),
        )

    def _show_remote_favorites(self, values: list[str], message: str) -> None:
        self.remote_favorites.clear()
        self.remote_favorites.addItems(values)
        self.favorite_status.setText(message)

    def _populate_local_favorites(self) -> None:
        self.local_favorites.clear()
        self.local_favorites.addItems(state.load_local_favorites())

    def _add_local_favorite(self) -> None:
        content_id = self._valid_content_id(self.local_favorite_edit.text())
        if not content_id:
            self.favorite_status.setText("Informe um ID de conteúdo válido para guardar localmente.")
            return
        values = state.load_local_favorites()
        if content_id not in values:
            values.append(content_id)
            state.save_local_favorites(values)
        self.local_favorite_edit.clear()
        self._populate_local_favorites()

    def _remove_local_favorite(self) -> None:
        item = self.local_favorites.currentItem()
        if not item:
            self.favorite_status.setText("Selecione um ID local para remover.")
            return
        state.save_local_favorites(
            [value for value in state.load_local_favorites() if value != item.text()]
        )
        self._populate_local_favorites()

    def _import_local_favorites(self) -> None:
        values = state.load_local_favorites()
        if not values:
            self.favorite_status.setText("Adicione IDs locais antes de importar a lista.")
            return
        self._run_account_task(
            lambda _emit: self._account.import_favorites(values),
            lambda remote: self._show_remote_favorites(remote, f"{len(remote)} favorito(s) importado(s) para a conta."),
        )

    @staticmethod
    def _open_external(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def _open_oauth(self, provider: str) -> None:
        self._open_external(account.AccountClient.oauth_url(provider))
        self.account_status.setText(
            "OAuth aberto no navegador. Por segurança, cookies do navegador não são compartilhados "
            "com o instalador; use e-mail e senha para criar a sessão nesta janela."
        )

    def _save(self) -> None:
        settings = state.load_settings()
        path = self.edit.text().strip()
        if path:
            try:
                Path(path).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.warning(self, "Pasta de downloads", f"Não foi possível usar esta pasta:\n{exc}")
                return
        settings.update({
            "download_dir": path,
            "check_translation_updates": self.chk_tr.isChecked(),
            "check_installer_updates": self.chk_in.isChecked(),
            "theme": self.theme_combo.currentData() or "phantasie",
            "text_scale": self.text_scale.value(),
            "underline_links": self.underline_links.isChecked(),
            "ui_density": self.density_combo.currentData() or "comfortable",
            "saturation": self.saturation.value(),
            "contrast": self.contrast.value(),
            "reduce_motion": self.reduce_motion.isChecked(),
        })
        try:
            state.save_settings(settings)
        except OSError as exc:
            QMessageBox.warning(self, "Configurações", f"Não foi possível salvar as configurações:\n{exc}")
            return
        style.apply_settings(settings, QApplication.instance())
        self.accept()
