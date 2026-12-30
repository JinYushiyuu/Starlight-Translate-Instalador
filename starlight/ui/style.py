"""Tema clássico Starlight com a identidade visual Phantasie + utilitários de imagem."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

BG = "#111214"
SIDEBAR = "#0a0a0b"
PANEL = "#18191c"
CARD = "#202125"
CARD_HOVER = "#2a2b30"
CARD_SELECTED = "#292a2f"
ACCENT = "#ffd400"
TEXT = "#ffffff"
MUTED = "#a7a8ad"
SOFT = "#d5d5d8"
GREEN = "#55b867"
BLUE = "#5a626e"
RED = "#c74747"
ORANGE = ACCENT
CYAN = ACCENT

QSS = f"""
QWidget {{ background: transparent; color: {TEXT}; font-family: "Segoe UI"; font-size: 13px; }}
QDialog, QMessageBox {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid #414247; padding: 6px 8px; }}
QPushButton {{ background: {CARD}; color: {TEXT}; border: 1px solid #303136; border-radius: 6px; padding: 8px 14px; font-weight: 600; }}
QPushButton:hover {{ background: {CARD_HOVER}; border-color: #414247; }}
QPushButton:pressed {{ background: #34353a; }}
QPushButton:focus {{ border: 2px solid {ACCENT}; }}
QPushButton:disabled {{ background: {CARD}; color: #85868c; border-color: #292a2e; }}
QPushButton[role="primary"] {{ background: {ACCENT}; color: {SIDEBAR}; border-color: {ACCENT}; font-size: 14px; font-weight: 700; }}
QPushButton[role="primary"]:hover {{ background: #ffe34d; border-color: #ffe34d; }}
QPushButton[role="blue"] {{ background: #33353a; border-color: #414247; font-size: 14px; font-weight: 700; }}
QPushButton[role="blue"]:hover {{ background: #414247; }}
QPushButton[role="orange"] {{ background: {ACCENT}; color: {SIDEBAR}; border-color: {ACCENT}; font-size: 14px; font-weight: 700; }}
QPushButton[role="orange"]:hover {{ background: #ffe34d; border-color: #ffe34d; }}
QPushButton[role="danger"] {{ background: {RED}; border-color: {RED}; }}
QPushButton[role="danger"]:hover {{ background: #d95757; border-color: #d95757; }}
QPushButton[role="primary"]:disabled, QPushButton[role="blue"]:disabled, QPushButton[role="orange"]:disabled, QPushButton[role="danger"]:disabled {{ background: {CARD}; color: #85868c; border-color: #292a2e; }}
QProgressBar {{ background: #292a2e; border: none; border-radius: 4px; height: 18px; text-align: center; color: white; font-size: 11px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QListWidget {{ background: {SIDEBAR}; border: none; outline: none; }}
QListWidget#settingsSections::item {{ padding: 8px 10px; border-radius: 4px; }}
QListWidget#settingsSections::item:hover {{ background: {CARD_HOVER}; }}
QListWidget#settingsSections::item:selected {{ background: {CARD_SELECTED}; color: {ACCENT}; }}
QScrollArea {{ border: none; background: {BG}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #3b3c41; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QLineEdit {{ background: {SIDEBAR}; border: 1px solid #3a3b40; border-radius: 5px; padding: 8px 10px; selection-background-color: {ACCENT}; selection-color: {SIDEBAR}; }}
QLineEdit:hover {{ border-color: #55565c; }}
QLineEdit:focus {{ border: 2px solid {ACCENT}; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 3px; background: {SIDEBAR}; border: 1px solid #55565c; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; }}
QCheckBox:focus, QRadioButton:focus {{ color: {ACCENT}; }}
"""


def style_button(btn, role: str = "") -> None:
    btn.setProperty("role", role)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def load_pixmap(path: Optional[Path]) -> Optional[QPixmap]:
    if not path:
        return None
    pm = QPixmap(str(path))
    return None if pm.isNull() else pm


def rounded_icon(pm: Optional[QPixmap], size: int = 32, radius: int = 5) -> QPixmap:
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(path)
    if pm is None:
        p.fillRect(0, 0, size, size, QColor("#3d4450"))
        p.setPen(QColor("#aeb4bd"))
        p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "?")
    else:
        scaled = pm.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
    p.end()
    return out

QSS += f"""
QComboBox {{ background: {SIDEBAR}; border: 1px solid #3a3b40; border-radius: 5px; padding: 7px 10px; }}
QComboBox:hover {{ border-color: #55565c; }}
QComboBox:focus {{ border: 2px solid {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {PANEL}; color: {TEXT}; selection-background-color: {CARD_SELECTED}; border: 1px solid #3a3b40; outline: none; }}
QComboBox QAbstractItemView::item:selected {{ color: {ACCENT}; }}
QMenu {{ background: {PANEL}; color: {TEXT}; border: 1px solid #3a3b40; padding: 5px; }}
QMenu::item {{ padding: 7px 24px 7px 26px; border-radius: 4px; }}
QMenu::item:selected {{ background: {CARD_SELECTED}; color: {ACCENT}; }}
QMenu::item:disabled {{ color: {MUTED}; }}
QMenu::separator {{ height: 1px; background: #3a3b40; margin: 5px 4px; }}
QTabWidget::pane {{ background: {BG}; border: none; }}
QTabBar::tab {{ background: {CARD}; color: {MUTED}; border: 1px solid #303136; padding: 8px 16px; min-width: 96px; }}
QTabBar::tab:hover {{ background: {CARD_HOVER}; color: {TEXT}; }}
QTabBar::tab:selected {{ background: {BG}; color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:focus {{ border: 2px solid {ACCENT}; }}
"""

BASE_QSS = QSS
BASE_COLORS = {
    "BG": BG, "SIDEBAR": SIDEBAR, "PANEL": PANEL, "CARD": CARD,
    "CARD_HOVER": CARD_HOVER, "CARD_SELECTED": CARD_SELECTED, "ACCENT": ACCENT,
    "TEXT": TEXT, "MUTED": MUTED, "SOFT": SOFT, "GREEN": GREEN, "BLUE": BLUE,
    "RED": RED, "ORANGE": ORANGE, "CYAN": CYAN,
}
ACTIVE_COLORS = dict(BASE_COLORS)
_THEMES = {
    "dark": {
        "BG": "#111318", "SIDEBAR": "#191c23", "PANEL": "#15181e",
        "CARD": "#272b34", "CARD_HOVER": "#383e49", "CARD_SELECTED": "#383e49",
        "ACCENT": "#4b9bea", "TEXT": "#f5f6f8", "MUTED": "#b1b7c2",
        "SOFT": "#d8dbe1", "GREEN": "#47b900", "BLUE": "#4b9bea",
        "RED": "#d04b4b", "ORANGE": "#e67e22", "CYAN": "#00bbf9",
    },
    "light": {
        "BG": "#f5f6f8", "SIDEBAR": "#e9edf2", "PANEL": "#ffffff",
        "CARD": "#e1e6ed", "CARD_HOVER": "#d1d9e3", "CARD_SELECTED": "#c5d0df",
        "ACCENT": "#1769aa", "TEXT": "#17202b", "MUTED": "#586575",
        "SOFT": "#303c49", "GREEN": "#287a00", "BLUE": "#1769aa",
        "RED": "#a83232", "ORANGE": "#a54c00", "CYAN": "#007f9e",
    },
    "starlight": {
        "BG": "#11131f", "SIDEBAR": "#171a28", "PANEL": "#1d2030",
        "CARD": "#272a3d", "CARD_HOVER": "#353951", "CARD_SELECTED": "#3b3d58",
        "ACCENT": "#c092ff", "TEXT": "#f9f7ff", "MUTED": "#b7b5c9",
        "SOFT": "#dedcf0", "GREEN": "#55b867", "BLUE": "#879aff",
        "RED": "#c74747", "ORANGE": "#c092ff", "CYAN": "#879aff",
    },
    "phantasie": dict(BASE_COLORS),
}
_INLINE_COLOR_ALIASES = {
    "#414247": "CARD_HOVER", "#303136": "CARD", "#34353a": "CARD_HOVER",
    "#85868c": "MUTED", "#292a2e": "CARD", "#33353a": "CARD",
    "#3b3c41": "CARD_HOVER", "#3a3b40": "CARD_HOVER", "#55565c": "CARD_HOVER",
    "#ffe34d": "ACCENT", "#35363b": "CARD_HOVER", "#252a34": "CARD",
    "#242529": "CARD", "#f1c40f": "ACCENT", "#8c95a5": "MUTED",
    "#aeb4bd": "MUTED", "#3d4450": "CARD_HOVER",
}


def _setting_int(settings: dict, key: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(settings.get(key, default))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _with_saturation(value: str, saturation: int) -> str:
    if saturation == 100:
        return value
    color = QColor(value)
    if color.isValid():
        hue, current, lightness, alpha = color.getHsl()
        color.setHsl(hue, min(255, round(current * saturation / 100)), lightness, alpha)
        return color.name()
    return value


def _contrast_theme(theme: dict, contrast: int) -> dict:
    result = dict(theme)
    if contrast == 100:
        return result
    if contrast >= 145:
        result.update({
            "BG": "#000000", "SIDEBAR": "#000000", "PANEL": "#000000",
            "CARD": "#111111", "CARD_HOVER": "#303030", "CARD_SELECTED": "#303030",
            "ACCENT": "#ffff00", "GREEN": "#ffff00", "BLUE": "#ffff00",
            "RED": "#ff7070", "ORANGE": "#ffff00", "CYAN": "#ffff00",
            "TEXT": "#ffffff", "MUTED": "#e0e0e0", "SOFT": "#ffffff",
        })
        return result
    factor = round(100 + abs(contrast - 100) * 0.35)
    dark = QColor(theme["BG"]).lightness() < 128
    for key in ("BG", "SIDEBAR", "PANEL", "CARD", "CARD_HOVER", "CARD_SELECTED"):
        color = QColor(result[key])
        lighten = dark if contrast < 100 else not dark
        result[key] = (color.lighter(factor) if lighten else color.darker(factor)).name()
    for key in ("TEXT", "MUTED", "SOFT"):
        color = QColor(result[key])
        lighten = dark if contrast > 100 else not dark
        result[key] = (color.lighter(factor) if lighten else color.darker(factor)).name()
    return result


def _palette(colors: dict) -> QPalette:
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "BG"), (QPalette.Base, "PANEL"),
        (QPalette.AlternateBase, "SIDEBAR"), (QPalette.Button, "CARD"),
        (QPalette.WindowText, "TEXT"), (QPalette.Text, "TEXT"),
        (QPalette.ButtonText, "TEXT"), (QPalette.Link, "ACCENT"),
        (QPalette.Highlight, "ACCENT"),
    ):
        palette.setColor(role, QColor(colors[key]))
    palette.setColor(QPalette.HighlightedText, QColor(colors["SIDEBAR"]))
    return palette


def apply_settings(settings: dict, app) -> None:
    """Apply persisted theme and accessibility preferences to the Qt application."""
    if app is None:
        return
    theme_name = str(settings.get("theme", "phantasie"))
    contrast = _setting_int(settings, "contrast", 100, 50, 150)
    colors = _contrast_theme(_THEMES.get(theme_name, _THEMES["phantasie"]), contrast)
    saturation = _setting_int(settings, "saturation", 100, 0, 200)
    if contrast < 145:
        for key in ("ACCENT", "BLUE", "CYAN"):
            colors[key] = _with_saturation(colors[key], saturation)

    previous = dict(ACTIVE_COLORS)
    replacements = {
        BASE_COLORS[key]: colors[key]
        for key in BASE_COLORS
        if key not in ("ORANGE", "CYAN")
    }
    aliases = {literal: colors[key] for literal, key in _INLINE_COLOR_ALIASES.items()}
    replacements.update(aliases)
    qss = BASE_QSS
    for old, new in replacements.items():
        qss = qss.replace(old, new)

    scale = _setting_int(settings, "text_scale", 100, 80, 150) / 100
    qss = re.sub(
        r"font-size:\s*(\d+(?:\.\d+)?)px",
        lambda match: f"font-size: {round(float(match.group(1)) * scale)}px",
        qss,
    )
    density = settings.get("ui_density", "comfortable")
    if density == "compact":
        qss = qss.replace("padding: 8px 14px", "padding: 5px 10px").replace("padding: 8px 10px", "padding: 5px 8px")
    elif density == "spacious":
        qss = qss.replace("padding: 8px 14px", "padding: 11px 18px").replace("padding: 8px 10px", "padding: 10px 12px")
    qss += " QLabel a { color: palette(link); text-decoration: %s; }" % (
        "underline" if settings.get("underline_links", False) else "none"
    )
    app.setStyleSheet(qss)
    app.setPalette(_palette(colors))

    for widget in QApplication.allWidgets():
        original = widget.property("_phantasie_base_style")
        if original is None:
            original = widget.styleSheet()
            widget.setProperty("_phantasie_base_style", original)
        updated = original
        widget_replacements = dict(replacements)
        widget_replacements.update({
            previous[key]: colors[key]
            for key in previous
            if key not in ("ORANGE", "CYAN") or previous[key] != previous["ACCENT"]
        })
        for old, new in widget_replacements.items():
            updated = updated.replace(old, new)
        if density == "compact":
            updated = updated.replace("padding: 8px 14px", "padding: 5px 10px").replace("padding: 8px 10px", "padding: 5px 8px")
        elif density == "spacious":
            updated = updated.replace("padding: 8px 14px", "padding: 11px 18px").replace("padding: 8px 10px", "padding: 10px 12px")
        updated = re.sub(
            r"font-size:\s*(\d+(?:\.\d+)?)px",
            lambda match: f"font-size: {round(float(match.group(1)) * scale)}px",
            updated,
        )
        widget.setStyleSheet(updated)

    globals().update({key: colors[key] for key in BASE_COLORS})
    ACTIVE_COLORS.update(colors)
    base_font = app.property("_phantasie_base_font")
    if base_font is None:
        base_font = app.font()
        app.setProperty("_phantasie_base_font", base_font)
    font = app.font()
    font.setPointSizeF(base_font.pointSizeF() * scale)
    app.setFont(font)

    reduce_motion = bool(settings.get("reduce_motion", False))
    app.setProperty("reduceMotion", reduce_motion)
    for effect in (
        Qt.UI_AnimateMenu, Qt.UI_FadeMenu, Qt.UI_AnimateCombo,
        Qt.UI_AnimateTooltip, Qt.UI_FadeTooltip,
    ):
        QApplication.setEffectEnabled(effect, not reduce_motion)
