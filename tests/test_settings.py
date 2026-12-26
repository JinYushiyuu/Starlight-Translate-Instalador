import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from starlight import state
from starlight.ui import style
from starlight.ui.dialogs import SettingsDialog


@pytest.fixture
def app():
    application = QApplication.instance() or QApplication([])
    yield application
    style.apply_settings(state.DEFAULT_SETTINGS, application)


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
    } == {"light", "dark", "phantasie"}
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
    dialog.theme_volume.setValue(65)
    dialog.theme_fade_in.setValue(3)
    dialog.theme_fade_out.setValue(4)
    dialog.theme_duration.setCurrentIndex(dialog.theme_duration.findData(30))
    dialog.theme_play_unfocused.setChecked(True)

    saved = state.load_settings()
    assert saved["theme"] == "phantasie"
    assert saved["text_scale"] == 125
    assert saved["underline_links"] is True
    assert saved["ui_density"] == "compact"
    assert saved["saturation"] == 140
    assert saved["contrast"] == 120
    assert saved["reduce_motion"] is True
    assert saved["theme_volume"] == 65
    assert saved["theme_fade_in_seconds"] == 3
    assert saved["theme_fade_out_seconds"] == 4
    assert saved["theme_duration_seconds"] == 30
    assert saved["theme_play_when_unfocused"] is True
    assert saved["download_dir"] == str(tmp_path / "keep-this")
    assert saved["check_installer_updates"] is False
    assert app.property("reduceMotion") is True
    assert "text-decoration: underline" in app.styleSheet()
    dialog.close()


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
        ("Phantasie Translate", "Discord"): "https://discord.gg/AbMZt5HyFD",
        ("Phantasie Translate", "X"): "https://twitter.com/PhantasieT",
        ("Phantasie Translate", "Facebook"): "https://www.facebook.com/phantasietranslate",
        ("Phantasie Translate", "YouTube"): "https://www.youtube.com/@PhantasieTranslate",
        ("Starlight Translate", "Discord"): "https://discord.gg/M82DH4sMqS",
        ("Starlight Translate", "X"): "https://x.com/Starlight_Tradu",
    }
    assert set(dialog.social_buttons) == set(expected)

    opened = []
    monkeypatch.setattr(
        "starlight.ui.settings_dialog.QDesktopServices.openUrl",
        lambda url: opened.append(url.toString()),
    )
    for key, button in dialog.social_buttons.items():
        button.click()
        assert opened[-1] == expected[key]
    dialog.close()
