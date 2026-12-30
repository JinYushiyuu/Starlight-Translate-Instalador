import zipfile

import pytest

from starlight import catalog, installer


def test_github_packages():
    games = catalog.load_bundled().games
    expected = {"KonoSuba", "Neptunia-RPG", "Disgaea-5", "Hookah-Haze", "Rune-Factory-Guardians-of-Azuma"}
    repos = {f"StarlightTranslate/{name}-Download" for name in expected}
    found = set()
    for game in games:
        for version in game.versions:
            if version.github in repos:
                assert game.required_files and version.available
                assert version.url == (
                    f"https://github.com/{version.github}/releases/download/"
                    f"{version.version}/{version.github_asset}"
                )
                assert len(version.sha256) == 64 and version.size > 0
                found.add(version.github)
    assert found == repos


@pytest.mark.parametrize("ultrawide", ["off", "on"])
def test_konosuba_optional_files(tmp_path, ultrawide):
    game = catalog.load_bundled().game(installer.KONOSUBA_ID)
    assert catalog.default_options(game.options) == {"ultrawide": "off"}
    folder = tmp_path / "game"
    folder.mkdir()
    (folder / "dxgi.dll").write_bytes(b"original")
    package = tmp_path / "package.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("LEIA-ME.txt", "instructions")
        archive.writestr("KONOSUBA_LFD_Data/resources.assets", "ptbr")
        archive.writestr("Ultrawide (opcional)/dxgi.dll", "new")
        archive.writestr("Ultrawide (opcional)/KonosubaUltrawide.ini", "config")
    installer.install(folder, package, game.id, "v1", "0.5", options={"ultrawide": ultrawide})
    assert (folder / "KONOSUBA_LFD_Data/resources.assets").read_bytes() == b"ptbr"
    assert not (folder / "LEIA-ME.txt").exists()
    assert not (folder / "Ultrawide (opcional)").exists()
    assert (folder / "dxgi.dll").read_bytes() == (b"new" if ultrawide == "on" else b"original")
    assert (folder / "KonosubaUltrawide.ini").exists() == (ultrawide == "on")
    installer.uninstall(folder)
    assert (folder / "dxgi.dll").read_bytes() == b"original"
    assert not (folder / "KonosubaUltrawide.ini").exists()
