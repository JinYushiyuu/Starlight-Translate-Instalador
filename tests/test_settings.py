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
        "Conta", "Geral", "Aparência", "Acessibilidade",
    ]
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


def test_server_account_role_is_display_only_and_unknown_roles_are_common(tmp_path, monkeypatch, app):
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    dialog = SettingsDialog()
    dialog._update_account_display({
        "id": "user-1", "username": "Ana", "email": "ana@example.com", "role": "administrador",
    })
    assert dialog.account_role.text() == "Papel informado pelo servidor: Administrador"
    dialog._update_account_display({
        "id": "user-2", "username": "Bia", "email": "bia@example.com", "role": "unknown",
    })
    assert dialog.account_role.text() == "Papel informado pelo servidor: Usuário Comum"
    dialog.close()
