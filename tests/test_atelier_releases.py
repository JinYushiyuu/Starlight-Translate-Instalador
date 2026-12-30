"""Traduções da série Atelier publicadas em Releases do GitHub."""
import pytest

from starlight import catalog, installer, steam

# id -> (repositório, .zip, arquivos que identificam o jogo)
PAKS = ["Data/PACK01.PAK", "Data/PACK02.PAK", "Data/PACK00_04_01.PAK"]
GAMES = {
    "atelier-sophie-dx": ("Atelier-Sophie-1-DX-Download", "Atelier.Sophie.1.DX.PTBR-PC.zip",
                          ["Atelier_Sophie_DX.exe", "PACK00_02.PAK", "PACK01.PAK", "PACK02_02.PAK"]),
    "atelier-sophie-2": ("Atelier-Sophie-2-Download", "Atelier.Sophie.2.PTBR-PC.zip", ["Atelier_Sophie_2.exe", *PAKS]),
    "atelier-ryza-2": ("Atelier-Ryza-2-DX-Download", "Atelier.Ryza.2.DX.PTBR-PC.zip", ["Atelier_Ryza_2_DX.exe", *PAKS]),
    "atelier-ryza-3": ("Atelier-Ryza-3-DX-Download", "Atelier.Ryza.3.DX.PTBR-PC.zip", ["Atelier_Ryza_3_DX.exe", *PAKS]),
    "atelier-yumia": ("Atelier-Yumia-PTBR-Download", "Atelier.Yumia.PTBR.PC.zip",
                      ["Atelier_Yumia.exe", "Data/PACK00.pak", "Motor/root.font.enUS.lang"]),
    "atelier-marie-remake": ("Atelier-Marie-Remake-Download", "Atelier.Marie.PTBR-PC.zip",
                             ["Atelier_Marie_Remake.exe", *PAKS]),
    "atelier-resleriana": ("Atelier-Resleriana-Download", "Atelier.Resleriana.PTBR-PC.zip",
                           ["AtelierReslerianaRW.exe", "AtelierReslerianaRW_Data/StreamingAssets/aa/catalog.json"]),
}


@pytest.mark.parametrize("gid", GAMES)
def test_release_libera_o_download(gid):
    repo, asset, _ = GAMES[gid]
    g = catalog.load_bundled().game(gid)
    v = g.default()
    assert (v.github, v.github_asset) == (f"StarlightTranslate/{repo}", asset)
    url = f"https://github.com/{v.github}/releases/download/0.5/{asset}"
    assert catalog._apply_github_release(v, {"tag": "0.5", "assets": [{"name": asset, "url": url}]})
    assert g.available and v.url == url and v.version == "0.5"


def test_cada_repositorio_aparece_uma_unica_vez():
    repos = [v.github for g in catalog.load_bundled().games for v in g.versions if v.github]
    assert len(repos) == len(set(repos))


def test_cada_jogo_encontra_so_a_propria_pasta(tmp_path):
    for gid, (_, _, files) in GAMES.items():
        for rel in files:
            p = tmp_path / "steamapps" / "common" / gid / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
    cat = catalog.load_bundled()
    for gid in GAMES:
        g = cat.game(gid)
        found = steam.find_in_steam(g.required_files, roots=[tmp_path], name=g.name)
        assert found is not None and found.name == gid


def test_comando_linux_de_cada_jogo():
    cat = catalog.load_bundled()
    dll = {g.id: g.linux_launch for g in cat.games if g.linux_launch}
    esperado = {gid: "dxgi" for gid in ("atelier-ryza-1", "atelier-ryza-2", "atelier-ryza-3",
                                        "atelier-sophie-dx", "atelier-sophie-2", "atelier-marie-remake")}
    esperado |= {"trails-in-the-sky-1st-chapter": "xinput1_4", "persona-4-golden": "dinput8"}
    esperado["disgaea-5-complete"] = "dxgi"
    assert dll == {gid: f'WINEDLLOVERRIDES="{d}=n,b" %command%' for gid, d in esperado.items()}
    assert cat.game("atelier-yumia").linux_launch == cat.game("atelier-resleriana").linux_launch == ""
    assert cat.game("atelier-karia").linux_launch is None


def test_caixinha_linux_troca_e_copia_o_comando(monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path))
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from starlight.ui import main_window as mw

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(mw, "IS_LINUX", True)
    monkeypatch.setattr(mw.MainWindow, "_load_project_gallery", lambda *a: None)
    cat = catalog.load_bundled()
    for g in cat.games:
        if g.default() is not None:  # projetos só de vitrine não têm versão para baixar
            g.default().available = g.linux_launch is not None
    w = mw.MainWindow(cat)
    for g in cat.games:
        w._show_game(g)
        assert w.linux_box.isHidden() == (g.linux_launch is None)
        assert w.linux_box.command.text() == (g.linux_launch or "")
        assert w.linux_box.cmd_row.isHidden() == (not g.linux_launch)
    w._show_game(cat.game("persona-4-golden"))
    w.linux_box.btn_copy.click()
    assert app.clipboard().text() == 'WINEDLLOVERRIDES="dinput8=n,b" %command%'
    monkeypatch.setattr(mw, "IS_LINUX", False)
    w._show_game(cat.game("persona-4-golden"))
    assert w.linux_box.isHidden()
