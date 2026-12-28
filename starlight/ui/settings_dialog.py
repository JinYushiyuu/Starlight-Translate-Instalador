"""Settings pages for Phantasie Translate preferences and project information."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton,
    QScrollArea, QMessageBox, QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

try:
    from .. import __version__, app_config, paths, state
    from . import style
except ImportError:
    _package_root = str(Path(__file__).resolve().parents[2])
    if _package_root not in sys.path:
        sys.path.insert(0, _package_root)

    from starlight import __version__, app_config, paths, state
    from starlight.ui import style


class SettingsDialog(QDialog):
    SOCIAL_ICON_FILES = {
        "X": "twitter-x.svg",
        "Discord": "discord.svg",
        "Facebook": "facebook.svg",
        "YouTube": "youtube.svg",
        "Instagram": "instagram.svg",
        "Telegram": "telegram.svg",
        "Bluesky": "bluesky.svg",
        "Site Oficial": "globe.svg",
    }

    SOCIAL_LINK_GROUPS = (
        ("Phantasie Translate", (
            ("Site Oficial", "https://www.phantasietranslate.com.br/"),
            ("Discord", "https://discord.gg/AbMZt5HyFD"),
            ("X", "https://twitter.com/PhantasieT"),
            ("Facebook", "https://www.facebook.com/phantasietranslate"),
            ("YouTube", "https://www.youtube.com/@PhantasieTranslate"),
        )),
        ("Starlight Translate", (
            ("Site Oficial", "https://starlight-translate.com.br/"),
            ("Discord", "https://discord.gg/M82DH4sMqS"),
            ("X", "https://x.com/Starlight_Tradu"),
        )),
        ("Saruê Fansubs", (
            ("X", "https://x.com/saruefansubs"),
        )),
        ("Despair Raid", (
            ("Site Oficial", "https://despairraid.wordpress.com/"),
            ("X", "https://x.com/DanganBR"),
            ("Bluesky", "https://bsky.app/profile/despairraid.bsky.social"),
            ("Discord", "http://discord.gg/aNHbS9n"),
        )),
        ("Elite dos Quatro Traduções", (
            ("Site Oficial", "https://e4t.com.br/"),
            ("Discord", "https://discord.gg/GRrQaWQ"),
            ("YouTube", "https://www.youtube.com/@ElitedosQuatroTradu%C3%A7%C3%B5es"),
            ("Facebook", "https://www.facebook.com/Elite4Traducoes"),
        )),
        ("Equipe Aletheia [SHCYZ]", (
            ("X", "https://x.com/SHCYZtraducoes"),
        )),
        ("Equipe Atlantis", (
            ("X", "https://x.com/AtlantisP3P"),
            ("Bluesky", "https://bsky.app/profile/equipeatlantis.bsky.social"),
        )),
        ("Equipe Revelations", (
            ("X", "https://x.com/gusteen2"),
        )),
        ("Retro Jogos", (
            ("Site Oficial", "https://www.retro-jogos.com/"),
            ("Discord", "https://discord.com/invite/d46qkHFRyu"),
            ("X", "https://x.com/RetroJogosOFC"),
            ("Facebook", "https://www.facebook.com/RetroJogosOficial"),
            ("YouTube", "https://www.youtube.com/RetroJogos"),
            ("Instagram", "https://www.instagram.com/retrojogosofc/"),
            ("Telegram", "https://t.me/joinchat/BOVWXhCMCZXjlLiENhyCLw"),
        )),
        ("Lleogame", (
            ("Facebook", "https://www.facebook.com/KHTZBR"),
        )),
        ("M.I.L. Traduções", (
            ("Site Oficial", "https://www.miltraducoes.com/"),
            ("Discord", "https://discord.com/invite/mUwjNTKCaC"),
            ("Facebook", "https://www.facebook.com/groups/778670577168507/?ref=share"),
        )),
    )

    def __init__(self, parent=None, catalog_info: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.setMinimumSize(800, 600)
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
        for section in ("Geral", "Aparência", "Acessibilidade", "Sobre"):
            self.sections.addItem(section)
        body.addWidget(self.sections)
        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        root.addLayout(body, 1)
        self.general_page = self._build_general_page()
        self.appearance_page = self._build_appearance_page()
        self.accessibility_page = self._build_accessibility_page()
        self.about_page = self._build_about_page()
        for page in (
            self.general_page, self.appearance_page,
            self.accessibility_page, self.about_page,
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

        settings = state.load_settings()
        style.apply_settings(settings, QApplication.instance())
        self._refresh_social_icons(settings.get("theme", "phantasie"))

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
            ("Starlight", "starlight"),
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
        self.preference_status = QLabel("Alterações por tema exigem reinício do instalador para aplicar.")
        self.preference_status.setWordWrap(True)
        self.preference_status.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        root.addWidget(self.preference_status)
        root.addStretch(1)

        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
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
        description = QLabel(
            "Ajustes de leitura, contraste e movimento são salvos neste dispositivo."
        )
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
    def _accessibility_slider(
        parent_layout, title: str, minimum: int, maximum: int, value: int, suffix: str = "%"
    ):
        row = QHBoxLayout()
        label = QLabel(title)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(max(minimum, min(maximum, value)))
        slider.setAccessibleName(title)
        value_label = QLabel(f"{slider.value()}{suffix}")
        slider.valueChanged.connect(lambda current: value_label.setText(f"{current}{suffix}"))
        row.addWidget(label)
        row.addWidget(slider, 1)
        row.addWidget(value_label)
        parent_layout.addLayout(row)
        return slider, value_label

    def _save_preferences(self, *_args) -> bool:
        settings = state.load_settings()
        previous_theme = settings.get("theme", "phantasie")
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
        if settings["theme"] != previous_theme:
            self._refresh_social_icons(settings["theme"])
        try:
            state.save_settings(settings)
        except OSError as exc:
            self.preference_status.setText(f"Não foi possível salvar as preferências: {exc}")
            self.preference_status.setStyleSheet(f"color: {style.RED};")
            return False
        return True

    def _theme_changed(self, *_args) -> None:
        if not self._save_preferences():
            return
        answer = QMessageBox.question(
            self,
            "Reiniciar instalador",
            "O tema foi aplicado. Deseja reiniciar o instalador agora?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self._restart_installer()

    def _restart_installer(self) -> None:
        process = QProcess(self)
        process.setProgram(sys.executable)
        if getattr(sys, "frozen", False):
            process.setArguments(sys.argv[1:])
        else:
            process.setArguments([str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])
        process.setWorkingDirectory(str(Path.cwd()))
        if not process.startDetached():
            QMessageBox.warning(
                self,
                "Reiniciar instalador",
                "Não foi possível iniciar outra instância do instalador.",
            )
            return
        QApplication.quit()

    @staticmethod
    def _social_icon_color(theme: str) -> str:
        return {
            "light": "#000000",
            "dark": "#ffffff",
            "phantasie": "#ffd400",
            "starlight": "#c092ff",
        }.get(theme, "#ffd400")

    def _refresh_social_icons(self, theme: str) -> None:
        color = self._social_icon_color(str(theme))
        for (_, name), button in self.social_buttons.items():
            icon_file = self.SOCIAL_ICON_FILES.get(name)
            if not icon_file:
                continue
            icon_path = paths.resource(f"img/social/{icon_file}")
            if not icon_path.exists():
                continue
            svg = icon_path.read_bytes().replace(
                b"currentColor", color.encode("ascii")
            )
            renderer = QSvgRenderer(QByteArray(svg))
            if not renderer.isValid():
                raise ValueError(f"Ícone social inválido: {icon_path}")
            pixmap = QPixmap(24, 24)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            button.setIcon(QIcon(pixmap))
            button.setIconSize(pixmap.size())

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

    def _build_about_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.about_scroll = scroll
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        heading = QLabel("Sobre")
        heading.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(heading)
        description = QLabel("Acesse as redes oficiais de cada equipe ou parceiros.")
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {style.MUTED};")
        root.addWidget(description)

        self.social_buttons = {}
        for group_name, links in self.SOCIAL_LINK_GROUPS:
            section, section_layout = self._section(group_name)
            grid = QGridLayout()
            for index, (name, url) in enumerate(links):
                button = QPushButton(name)
                button.setToolTip(f"Abrir {name} oficial de {group_name}")
                button.setAccessibleName(f"Abrir {name} oficial de {group_name}")
                button.clicked.connect(
                    lambda _checked=False, target=url: self._open_external(target)
                )
                self.social_buttons[(group_name, name)] = button
                grid.addWidget(button, index // 3, index % 3)
            section_layout.addLayout(grid)
            root.addWidget(section)
        root.addStretch(1)
        return page

    @staticmethod
    def _open_external(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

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