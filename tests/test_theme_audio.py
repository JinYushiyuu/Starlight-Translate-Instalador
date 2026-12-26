import json
from pathlib import Path

from starlight import catalog, paths
from starlight.theme_audio import ThemeAudioController


def test_each_bundled_project_has_a_theme_music_configuration_line():
    games = catalog.load_bundled().games

    assert len(games) == 20
    assert all(isinstance(game.theme_music, str) for game in games)
    assert all(not game.theme_music for game in games)


def test_theme_music_is_read_from_manifest():
    manifest_path = paths.resource("catalog/manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["games"][0]["theme_music"] = "gamethemes/atelier-ryza-1.mp3"

    parsed = catalog.parse(manifest)

    assert parsed.games[0].theme_music == "gamethemes/atelier-ryza-1.mp3"


def test_theme_audio_resolves_https_and_local_project_audio(tmp_path, monkeypatch):
    audio_file = tmp_path / "theme.mp3"
    audio_file.write_bytes(b"audio placeholder")
    monkeypatch.setattr("starlight.theme_audio.paths.resource", lambda _value: audio_file)

    assert ThemeAudioController._resolve_source(
        "https://cdn.example.test/theme.mp3"
    ).toString() == "https://cdn.example.test/theme.mp3"
    assert Path(
        ThemeAudioController._resolve_source("gamethemes/theme.mp3").toLocalFile()
    ) == audio_file
    assert ThemeAudioController._resolve_source("http://cdn.example.test/theme.mp3") is None
    assert ThemeAudioController._resolve_source("") is None
