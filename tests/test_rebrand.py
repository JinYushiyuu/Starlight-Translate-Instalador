"""Troca de nome Starlight -> Phantasie sem perder dados nem atualizações."""
import json
from pathlib import Path

from starlight import app_config, paths, state

ROOT = Path(__file__).resolve().parent.parent


def _use_base(monkeypatch, base):
    monkeypatch.delenv("STARLIGHT_CONFIG_DIR")
    monkeypatch.setenv("APPDATA" if paths.os.name == "nt" else "XDG_CONFIG_HOME", str(base))


def test_migra_registros_e_preferencias_uma_vez(tmp_path, monkeypatch):
    _use_base(monkeypatch, tmp_path)
    old = tmp_path / "StarlightTranslate"
    old.mkdir()
    (old / "installs.json").write_text(json.dumps({"ryza": {"path": str(tmp_path), "version_id": "v1", "version": "1.0"}}))
    (old / "settings.json").write_text(json.dumps({"download_dir": "/meus", "check_installer_updates": False}))

    assert paths.migrate_legacy_config() == ["settings.json", "installs.json"]
    assert state.load_installs()["ryza"]["version"] == "1.0"
    assert state.load_settings()["download_dir"] == "/meus"
    assert state.load_settings()["check_installer_updates"] is False

    state.forget_install("ryza")
    assert paths.migrate_legacy_config() == []  # não ressuscita o que foi removido depois
    assert "ryza" not in state.load_installs()
    assert "ryza" in json.loads((old / "installs.json").read_text())


def test_sem_pasta_antiga_nao_faz_nada(tmp_path, monkeypatch):
    _use_base(monkeypatch, tmp_path)
    assert paths.migrate_legacy_config() == []


def test_release_publica_nome_novo_e_antigo():
    workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
    for asset in (app_config.ASSET_WINDOWS, app_config.ASSET_LINUX):
        assert asset.startswith("Phantasie-")
        assert f"asset: {asset}" in workflow
        assert f"legacy: {asset.replace('Phantasie-', 'Starlight-')}" in workflow
