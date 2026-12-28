import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from starlight import state
from starlight.ui import style
from starlight.ui.dialogs import SettingsDialog


@pytest.fixture
def app():
    application = QApplication.instance() or QApplication([])
    yield application
    style.apply_settings(state.DEFAULT_SETTINGS, application)


@pytest.fixture(autouse=True)
def _destroy_dialogs():
    """No app o diálogo tem janela-pai; aqui não, então o Qt precisa destruí-lo (e não o GC)."""
    yield
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, SettingsDialog):
            widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_settings_pages_restore_features_and_default_to_phantasie(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    legacy_path = str(tmp_path / "legacy-downloads")
    state.save_settings({"download_dir": legacy_path, "custom": "preserved"})

    dialog = SettingsDialog()

    assert [dialog.sections.item(index).text() for index in range(dialog.sections.count())] == [
        "Geral", "Aparência", "Acessibilidade", "Sobre",
    ]
    assert not hasattr(dialog, "account_page")
    assert not hasattr(dialog, "_account")
    assert dialog.theme_combo.currentData() == "phantasie"
    assert {
        dialog.theme_combo.itemData(index)
        for index in range(dialog.theme_combo.count())
    } == {"light", "dark", "phantasie", "starlight"}
    assert dialog.edit.text() == legacy_path
    assert dialog.save_button.text() == "SALVAR"
    assert "Phantasie Translate • v" in dialog.footer_info.text()
    dialog.close()


def test_accessibility_preferences_apply_immediately_and_persist(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_settings({
        "download_dir": str(tmp_path / "keep-this"),
        "check_installer_updates": False,
    })
    dialog = SettingsDialog()

    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("phantasie"))
    dialog.text_scale.setValue(125)
    dialog.underline_links.setChecked(True)
    dialog.density_combo.setCurrentIndex(dialog.density_combo.findData("compact"))
    dialog.saturation.setValue(140)
    dialog.contrast.setValue(120)
    dialog.reduce_motion.setChecked(True)
    saved = state.load_settings()
    assert saved["theme"] == "phantasie"
    assert saved["text_scale"] == 125
    assert saved["underline_links"] is True
    assert saved["ui_density"] == "compact"
    assert saved["saturation"] == 140
    assert saved["contrast"] == 120
    assert saved["reduce_motion"] is True
    assert saved["download_dir"] == str(tmp_path / "keep-this")
    assert saved["check_installer_updates"] is False
    assert app.property("reduceMotion") is True
    assert "text-decoration: underline" in app.styleSheet()
    dialog.close()


def test_starlight_theme_uses_requested_colors(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_settings({"theme": "starlight"})

    style.apply_settings(state.load_settings(), app)

    assert style.ACCENT == "#c092ff"
    assert style.BLUE == "#879aff"
    assert style.CYAN == "#879aff"
    assert "#c092ff" in app.styleSheet()


def test_general_settings_save_download_path_and_update_checks(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path / "config"))
    download_path = tmp_path / "downloads"
    dialog = SettingsDialog()
    dialog.edit.setText(str(download_path))
    dialog.chk_tr.setChecked(False)
    dialog.chk_in.setChecked(False)

    dialog._save()

    saved = state.load_settings()
    assert download_path.is_dir()
    assert saved["download_dir"] == str(download_path)
    assert saved["check_translation_updates"] is False
    assert saved["check_installer_updates"] is False


def test_invalid_accessibility_values_fall_back_without_breaking_settings(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_settings({
        "theme": "unknown-theme",
        "ui_density": "unknown-density",
        "text_scale": "invalid",
        "saturation": 300,
        "contrast": 150,
    })

    dialog = SettingsDialog()

    assert dialog.theme_combo.currentData() == "phantasie"
    assert dialog.density_combo.currentData() == "comfortable"
    assert dialog.text_scale.value() == 100
    assert dialog.saturation.value() == 200
    assert dialog.contrast.value() == 150
    assert "#ffff00" in app.styleSheet()
    dialog.close()


def test_removed_theme_music_settings_are_ignored_and_not_resaved(tmp_path, monkeypatch):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_settings({
        "theme_volume": 60,
        "theme_fade_in_seconds": 3,
        "theme_fade_out_seconds": 4,
        "theme_duration_seconds": 30,
        "theme_play_when_unfocused": True,
        "muted_theme_ids": ["persona-5-royal"],
        "download_dir": str(tmp_path / "downloads"),
    })

    settings = state.load_settings()

    assert all(key not in settings for key in (
        "theme_volume",
        "theme_fade_in_seconds",
        "theme_fade_out_seconds",
        "theme_duration_seconds",
        "theme_play_when_unfocused",
        "muted_theme_ids",
    ))
    assert settings["download_dir"] == str(tmp_path / "downloads")
    state.save_settings(settings)
    saved = state.load_settings()
    assert all(key not in saved for key in (
        "theme_volume",
        "theme_fade_in_seconds",
        "theme_fade_out_seconds",
        "theme_duration_seconds",
        "theme_play_when_unfocused",
        "muted_theme_ids",
    ))


@pytest.mark.parametrize("removed_theme", ["classic_starlight", "device"])
def test_removed_themes_migrate_to_phantasie(tmp_path, monkeypatch, app, removed_theme):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    state.save_settings({"theme": removed_theme})

    assert state.load_settings()["theme"] == "phantasie"

    dialog = SettingsDialog()
    assert dialog.theme_combo.currentData() == "phantasie"
    dialog.close()


def test_about_page_keeps_each_team_official_socials_separate(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()
    expected = {
        ("Phantasie Translate", "Site Oficial"): "https://www.phantasietranslate.com.br/",
        ("Phantasie Translate", "Discord"): "https://discord.gg/AbMZt5HyFD",
        ("Phantasie Translate", "X"): "https://twitter.com/PhantasieT",
        ("Phantasie Translate", "Facebook"): "https://www.facebook.com/phantasietranslate",
        ("Phantasie Translate", "YouTube"): "https://www.youtube.com/@PhantasieTranslate",
        ("Starlight Translate", "Site Oficial"): "https://starlight-translate.com.br/",
        ("Starlight Translate", "Discord"): "https://discord.gg/M82DH4sMqS",
        ("Starlight Translate", "X"): "https://x.com/Starlight_Tradu",
        ("Saruê Fansubs", "X"): "https://x.com/saruefansubs",
        ("Despair Raid", "Site Oficial"): "https://despairraid.wordpress.com/",
        ("Despair Raid", "X"): "https://x.com/DanganBR",
        ("Despair Raid", "Bluesky"): "https://bsky.app/profile/despairraid.bsky.social",
        ("Despair Raid", "Discord"): "http://discord.gg/aNHbS9n",
        ("Elite dos Quatro Traduções", "Site Oficial"): "https://e4t.com.br/",
        ("Elite dos Quatro Traduções", "Discord"): "https://discord.gg/GRrQaWQ",
        ("Elite dos Quatro Traduções", "YouTube"): "https://www.youtube.com/@ElitedosQuatroTradu%C3%A7%C3%B5es",
        ("Elite dos Quatro Traduções", "Facebook"): "https://www.facebook.com/Elite4Traducoes",
        ("Equipe Aletheia [SHCYZ]", "X"): "https://x.com/SHCYZtraducoes",
        ("Equipe Atlantis", "X"): "https://x.com/AtlantisP3P",
        ("Equipe Atlantis", "Bluesky"): "https://bsky.app/profile/equipeatlantis.bsky.social",
        ("Equipe Revelations", "X"): "https://x.com/gusteen2",
        ("Retro Jogos", "Site Oficial"): "https://www.retro-jogos.com/",
        ("Retro Jogos", "Discord"): "https://discord.com/invite/d46qkHFRyu",
        ("Retro Jogos", "X"): "https://x.com/RetroJogosOFC",
        ("Retro Jogos", "Facebook"): "https://www.facebook.com/RetroJogosOficial",
        ("Retro Jogos", "YouTube"): "https://www.youtube.com/RetroJogos",
        ("Retro Jogos", "Instagram"): "https://www.instagram.com/retrojogosofc/",
        ("Retro Jogos", "Telegram"): "https://t.me/joinchat/BOVWXhCMCZXjlLiENhyCLw",
        ("Lleogame", "Facebook"): "https://www.facebook.com/KHTZBR",
        ("M.I.L. Traduções", "Site Oficial"): "https://www.miltraducoes.com/",
        ("M.I.L. Traduções", "Discord"): "https://discord.com/invite/mUwjNTKCaC",
        ("M.I.L. Traduções", "Facebook"): "https://www.facebook.com/groups/778670577168507/?ref=share",
    }
    assert set(dialog.social_buttons) == set(expected)

    opened = []
    monkeypatch.setattr(
        "starlight.ui.settings_dialog.QDesktopServices.openUrl",
        lambda url: opened.append(bytes(url.toEncoded()).decode("ascii")),
    )
    for key, button in dialog.social_buttons.items():
        button.click()
        assert opened[-1] == expected[key]
        if key[1] in dialog.SOCIAL_ICON_FILES:
            assert button.icon().isNull() is False
            assert button.iconSize().width() >= 20
    dialog.close()


def test_about_social_icons_follow_the_selected_theme(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()
    prompts = []
    monkeypatch.setattr(
        "starlight.ui.settings_dialog.QMessageBox.question",
        lambda *args: prompts.append(args) or QMessageBox.No,
    )
    button = dialog.social_buttons[("Phantasie Translate", "X")]

    for theme, expected_color in (
        ("light", "#000000"),
        ("dark", "#ffffff"),
        ("phantasie", "#ffd400"),
        ("starlight", "#c092ff"),
    ):
        dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData(theme))
        image = button.icon().pixmap(24, 24).toImage()
        assert any(
            image.pixelColor(x, y).name() == expected_color
            for y in range(image.height())
            for x in range(image.width())
        )

    assert len(prompts) == 4
    dialog.text_scale.setValue(110)
    assert len(prompts) == 4
    dialog.close()


def test_about_page_disables_horizontal_scrolling(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()

    assert dialog.about_scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    dialog.close()


def test_confirming_theme_restart_restarts_installer(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()
    restarted = []
    monkeypatch.setattr(
        "starlight.ui.settings_dialog.QMessageBox.question",
        lambda *args: QMessageBox.Yes,
    )
    monkeypatch.setattr(dialog, "_restart_installer", lambda: restarted.append(True))

    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("dark"))

    assert restarted == [True]
    dialog.close()
