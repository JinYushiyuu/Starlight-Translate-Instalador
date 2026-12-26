"""Tela de abertura (imagem aleatória + INICIAR + engrenagem)."""
from __future__ import annotations

import random
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import app_config, paths
from . import style

SLIDES = ["BR.jpg", "Estelle.jpg", "Rise.png", "Ryza.jpg", "Sophie.jpg"]


class IntroWindow(QWidget):
    start = Signal()
    settings = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Phantasie Translate")
        self.setMinimumSize(560, 400)
        self.resize(800, 550)
        self._source_bg: Optional[QPixmap] = None
        self._bg: Optional[QPixmap] = None
        files = [paths.resource(f"img/Starlight-slider/{n}") for n in SLIDES]
        files = [f for f in files if f.exists()]
        if files:
            pm = QPixmap(str(random.choice(files)))
            self._source_bg = None if pm.isNull() else pm
            self._resize_background()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 30, 32, 30)
        lay.setAlignment(Qt.AlignCenter)
        brand_row = QWidget()
        brand_layout = QHBoxLayout(brand_row)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(16)
        brand = QLabel()
        brand.setAlignment(Qt.AlignCenter)
        brand.setAccessibleName("Logo Phantasie")
        brand.setFixedSize(96, 96)
        logo_path = paths.resource("img/icon-app/Phantasie.png")
        logo = QPixmap(str(logo_path)) if logo_path.exists() else QPixmap()
        if not logo.isNull():
            brand.setPixmap(logo.scaled(90, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            brand.setText("PH")
            brand.setStyleSheet(f"font-size: 30px; font-weight: 800; color: {style.ACCENT};")
        wordmark = QLabel("PHANTASIE")
        wordmark.setAccessibleName("Phantasie Translate")
        wordmark.setStyleSheet(f"font-size: 30px; font-weight: 800; color: {style.ACCENT};")
        brand_layout.addWidget(brand)
        brand_layout.addWidget(wordmark)
        title = QLabel("Instalador de traduções")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 25px; font-weight: 700;")
        sub = QLabel("Um instalador que une as traduções da Starlight Translate e Phantasie Translate")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet(f"font-size: 14px; color: {style.SOFT};")
        self.btn = QPushButton("INICIAR")
        self.btn.setMinimumSize(200, 50)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setAccessibleName("Iniciar o catálogo de traduções")
        style.style_button(self.btn, "primary")
        self.btn.clicked.connect(self.start.emit)
        lay.addStretch(1)
        lay.addWidget(brand_row, alignment=Qt.AlignCenter)
        lay.addSpacing(12)
        lay.addWidget(title)
        lay.addSpacing(8)
        lay.addWidget(sub)
        lay.addSpacing(36)
        lay.addWidget(self.btn, alignment=Qt.AlignCenter)
        lay.addStretch(1)

        self.credit = QLabel(app_config.CREDITS_LINE, self)
        self.credit.setStyleSheet("font-size: 12px; font-weight: 700; color: #e2e2e4;")
        self.credit.adjustSize()
        self.gear = QPushButton("Configurações", self)
        self.gear.setFixedSize(132, 40)
        self.gear.setAccessibleName("Abrir configurações")
        self.gear.setToolTip("Configurações (pasta de download)")
        self.gear.setStyleSheet(f"QPushButton {{ border-radius: 8px; font-size: 12px; background: {style.CARD}; }} QPushButton:hover {{ background: {style.CARD_HOVER}; }} QPushButton:focus {{ border: 2px solid {style.ACCENT}; }}")
        self.gear.clicked.connect(self.settings.emit)
        self._position_footer()

    def _resize_background(self) -> None:
        if self._source_bg:
            self._bg = self._source_bg.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_background()
        self._position_footer()

    def _position_footer(self) -> None:
        if hasattr(self, "credit"):
            self.credit.move(25, self.height() - self.credit.height() - 22)
        if hasattr(self, "gear"):
            self.gear.move(self.width() - self.gear.width() - 24, self.height() - 60)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(style.BG))
        if self._bg:
            p.drawPixmap((self.width() - self._bg.width()) // 2, (self.height() - self._bg.height()) // 2, self._bg)
        p.fillRect(self.rect(), QColor(0, 0, 0, 140))
