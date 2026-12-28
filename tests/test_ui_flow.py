"""Teste ponta a ponta da interface (offscreen): baixa, instala, troca de versão,
atualiza e desinstala usando um servidor HTTP local."""
import io
import os
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PySide6 = pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QDesktopServices, QFontDatabase, QMovie
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTabWidget

from starlight import __version__, catalog, installer, state
from starlight.ui import main_window, style
from starlight.ui.main_window import BannerWidget, MainWindow, compute_action, pending_updates


def zbytes(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    if os.name == "nt":
        windows_font = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts" / "segoeui.ttf"
        if windows_font.exists():
            QFontDatabase.addApplicationFont(str(windows_font))
    a.setStyleSheet(style.QSS)
    return a


@pytest.fixture
def env(tmp_path, app, monkeypatch):
    blobs = {
        "/v1.zip": zbytes({"Data/PACK.PAK": b"V1-TRANSLATED", "extra_v1.txt": b"1"}),
        "/v2.zip": zbytes({"Data/PACK.PAK": b"V2-TRANSLATED-LONGER", "extra_v2.txt": b"2"}),
        "/v2b.zip": zbytes({"Data/PACK.PAK": b"V2-REVISED", "extra_v2.txt": b"2"}),
    }

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = blobs[self.path]
            self.send_response(200); self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"

    game_dir = tmp_path / "Persona 5 Royal"
    (game_dir / "Data").mkdir(parents=True)
    (game_dir / "P5R.exe").write_bytes(b"exe")
    (game_dir / "Data" / "PACK.PAK").write_bytes(b"ORIGINAL")

    doc = {"schema": 1, "games": [{
        "id": "p5r", "name": "Persona 5 Royal", "required_files": ["P5R.exe"], "default_version": "v2",
        "versions": [
            {"id": "v1", "label": "V1", "version": "1.0", "url": base + "/v1.zip"},
            {"id": "v2", "label": "V2", "version": "2.0", "url": base + "/v2.zip"},
            {"id": "v3", "label": "V3", "version": "3.0", "url": ""},
        ]}]}
    cat = catalog.parse(doc)
    monkeypatch.setenv("STARLIGHT_CONFIG_DIR", str(tmp_path / "cfg"))
    state.save_settings({**state.DEFAULT_SETTINGS, "download_dir": str(tmp_path / "dl")})
    state.forget_install("p5r")
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Yes))
    w = MainWindow(cat)
    yield w, cat, game_dir, blobs, srv
    w.close()
    srv.shutdown()


def wait_idle(w, timeout=15000):
    loop = QEventLoop()
    t = QTimer(); t.setInterval(30)
    elapsed = {"ms": 0}

    def tick():
        elapsed["ms"] += 30
        if not w._busy or elapsed["ms"] > timeout:
            loop.quit()
    t.timeout.connect(tick); t.start()
    QTimer.singleShot(50, lambda: None)
    loop.exec()
    t.stop()
    assert not w._busy, "job não terminou"


def run_job(w, g, v, folder):
    w._start_job(g, v, folder)
    wait_idle(w)


def test_p5r_versions_switch_update_uninstall(env):
    w, cat, game_dir, blobs, srv = env
    g = cat.game("p5r")
    pack = game_dir / "Data" / "PACK.PAK"

    # selecionado = versão padrão (V2); V3 está indisponível
    assert w._current_game.id == "p5r" and w._current_version_id == "v2"
    assert compute_action(g.version_by_id("v3"), None)[0] == "none"
    assert w.drawer.isVisibleTo(w) and set(w.drawer._cards) == {"v1", "v2", "v3"}

    # instala V1
    run_job(w, g, g.version_by_id("v1"), game_dir)
    assert pack.read_bytes() == b"V1-TRANSLATED"
    assert state.get_install("p5r")["version_id"] == "v1"
    assert not list((tmp := Path(state.download_dir())).glob("*.zip"))  # zip apagado após instalar

    # trocar para V2 (remove V1 e instala V2)
    run_job(w, g, g.version_by_id("v2"), game_dir)
    assert pack.read_bytes() == b"V2-TRANSLATED-LONGER"
    assert not (game_dir / "extra_v1.txt").exists() and (game_dir / "extra_v2.txt").exists()
    assert state.get_install("p5r")["version_id"] == "v2"

    # autor publica V2 revisada no manifest -> "update"
    g.version_by_id("v2").url = srv.server_address and g.version_by_id("v2").url.replace("/v2.zip", "/v2b.zip")
    g.version_by_id("v2").version = "2.1"
    rec = state.get_install("p5r")
    assert compute_action(g.version_by_id("v2"), rec)[0] == "update"
    assert [x[1].version for x in pending_updates(cat)] == ["2.1"]
    run_job(w, g, g.version_by_id("v2"), game_dir)
    assert pack.read_bytes() == b"V2-REVISED"
    assert compute_action(g.version_by_id("v2"), state.get_install("p5r"))[0] == "installed"

    # desinstalar restaura o original
    w._on_uninstall()
    wait_idle(w)
    assert pack.read_bytes() == b"ORIGINAL"
    assert not (game_dir / "extra_v2.txt").exists() and not (game_dir / "Starlight_Backup").exists()
    assert state.get_install("p5r") is None


def test_failed_download_leaves_game_untouched(env):
    w, cat, game_dir, blobs, srv = env
    g = cat.game("p5r")
    v = g.version_by_id("v1")
    v.sha256 = "0" * 64  # não confere
    run_job(w, g, v, game_dir)
    assert (game_dir / "Data" / "PACK.PAK").read_bytes() == b"ORIGINAL"
    assert not installer.has_translation(game_dir) and state.get_install("p5r") is None


def test_render_screenshots(env, tmp_path):
    w, cat, game_dir, blobs, srv = env
    g = cat.game("p5r")
    run_job(w, g, g.version_by_id("v1"), game_dir)
    w.resize(1100, 760); w.show()
    out = Path(os.environ.get("SHOT_DIR", tmp_path))
    out.mkdir(exist_ok=True, parents=True)
    w.grab().save(str(out / "p5r.png"))
    assert (out / "p5r.png").stat().st_size > 5000


def test_catalog_project_icon_displays_over_banner(app):
    cat = catalog.parse({"schema": 1, "games": [{
        "id": "test-icon",
        "name": "Projeto com logo",
        "project_icon": "img/icon-projects/Ryza_1.png",
    }]})
    w = MainWindow(cat)
    try:
        assert not w.banner.project_icon.isHidden()
        pixmap = w.banner.project_icon.pixmap()
        assert not pixmap.isNull()
        assert pixmap.width() <= 330 and pixmap.height() <= 130
    finally:
        w.close()


def test_animated_banner_plays_and_static_replacement_stops_it(app):
    path = catalog.local_image("img/banner/phantasie-catalog/atelier-ryza-2.gif")
    assert path is not None
    banner = BannerWidget()
    banner.set_banner(style.load_pixmap(path), animation_path=path)
    app.processEvents()
    assert banner._movie is not None
    assert banner._movie.frameCount() > 1
    assert banner._movie.state() == QMovie.Running

    static_path = catalog.local_image("img/banner/phantasie-catalog/atelier-ryza-1.webp")
    assert static_path is not None
    banner.set_banner(style.load_pixmap(static_path), animation_path=static_path)
    assert banner._movie is None


def test_gallery_video_and_technical_credits_display(app, monkeypatch):
    cat = catalog.parse({"schema": 1, "games": [{
        "id": "kh", "name": "Kingdom Hearts",
        "credits": {
            "editing": ["Pessoa revisora"],
            "developer": ["Estúdio"],
        },
        "gallery_videos": ["https://www.youtube.com/watch?v=video"],
    }]})
    opened = []
    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        lambda url: opened.append(url.toString()) or True,
    )
    monkeypatch.setattr(
        main_window,
        "run_task",
        lambda work, on_done, on_fail: on_done(work(lambda _: None)),
    )
    w = MainWindow(cat)
    try:
        assert len(w._gallery_video_buttons) == 1
        assert w._cr_labels["ed"][1].text() == "Pessoa revisora"
        assert w._cr_labels["dv"][1].text() == "Estúdio"
        w._gallery_video_buttons[0].click()
        assert opened == ["https://www.youtube.com/watch?v=video"]
        assert "1 vídeo" in w.gallery_status.text()
    finally:
        w.close()


def test_catalog_search_and_sort_keep_game_selection_in_sync(app):
    cat = catalog.parse({"schema": 1, "games": [
        {
            "id": "zeta",
            "name": "Zeta",
            "default_version": "v1",
            "versions": [{"id": "v1", "label": "V1", "version": "1", "size": 500}],
        },
        {
            "id": "alpha",
            "name": "Alpha",
            "default_version": "v1",
            "versions": [{"id": "v1", "label": "V1", "version": "1", "size": 100}],
        },
        {
            "id": "beta",
            "name": "Beta",
            "default_version": "v1",
            "versions": [{"id": "v1", "label": "V1", "version": "1"}],
        },
    ]})
    w = MainWindow(cat)
    try:
        assert [w.list.item(i).text() for i in range(w.list.count())] == ["Zeta", "Alpha", "Beta"]

        next(action for action in w.sort_menu.actions() if action.text() == "Nome: A-Z").trigger()
        assert [w.list.item(i).text() for i in range(w.list.count())] == ["Alpha", "Beta", "Zeta"]
        assert w._current_game.id == "zeta"

        w.search_input.setText("bEt")
        assert [w.list.item(i).text() for i in range(w.list.count())] == ["Beta"]
        assert w._current_game.id == "beta"

        w.search_input.clear()
        next(action for action in w.sort_menu.actions() if action.text() == "Download: menor primeiro").trigger()
        assert [w.list.item(i).text() for i in range(w.list.count())] == ["Alpha", "Zeta", "Beta"]
    finally:
        w.close()


def test_collection_selector_switches_the_active_game(app):
    cat = catalog.parse({"schema": 1, "games": [
        {
            "id": "pokemon-omega-ruby",
            "name": "Pokémon Omega Ruby",
            "collection": {"id": "pokemon-xy", "name": "Pokémon XY"},
            "description": "Omega Ruby",
        },
        {
            "id": "pokemon-alpha-sapphire",
            "name": "Pokémon Alpha Sapphire",
            "collection": {"id": "pokemon-xy", "name": "Pokémon XY"},
            "description": "Alpha Sapphire",
        },
    ]})
    w = MainWindow(cat)
    try:
        assert w.list.count() == 1
        assert w.list.item(0).text() == "Pokémon XY"
        assert w.collection_picker.isVisibleTo(w)
        assert w.collection_combo.count() == 2
        assert w._current_game.id == "pokemon-omega-ruby"

        w.collection_combo.setCurrentIndex(
            w.collection_combo.findData("pokemon-alpha-sapphire")
        )

        assert w._current_game.id == "pokemon-alpha-sapphire"
        assert w.lbl_title.text() == "Pokémon Alpha Sapphire"
        assert w.lbl_desc.text() == "Alpha Sapphire"
    finally:
        w.close()


def test_phantasie_visual_system_is_responsive_and_keyboard_accessible(env, app):
    w, _, _, _, _ = env
    w.resize(900, 640)
    w.show()
    app.processEvents()

    assert w.windowTitle().startswith("Phantasie Translate")
    assert w.minimumWidth() == 900
    assert w.findChild(QLabel, "phantasieBrand") is not None
    assert w.findChild(QTabWidget) is None
    assert w.footer_identity.text() == f"Phantasie Translate • v{__version__}"
    assert w.footer_avatar.pixmap() is not None and not w.footer_avatar.pixmap().isNull()
    assert w.btn_cfg.accessibleName() == "Abrir configurações"
    assert w.btn_cfg.text() == "Configurações"
    assert w.btn_redo.text() == "Reparar"
    assert w.btn_cfg.focusPolicy() != Qt.NoFocus
    assert w.drawer._cards["v2"].focusPolicy() != Qt.NoFocus
    assert "QPushButton:focus" in style.QSS and "QComboBox:focus" in style.QSS


def _opts_env(env):
    """Acrescenta as opções do P5R (codinomes + música) ao catálogo do teste."""
    w, cat, game_dir, blobs, srv = env
    base = f"http://127.0.0.1:{srv.server_port}"
    blobs["/classic.zip"] = zbytes({"Data/PACK.PAK": b"V2-CLASSIC-NAMES", "classic_note.txt": b"c"})
    blobs["/music.zip"] = zbytes({"Sound/battle.bin": b"MUSICA-PT"})
    doc = {"schema": 1, "games": [{
        "id": "p5r", "name": "Persona 5 Royal", "required_files": ["P5R.exe"], "default_version": "v2",
        "options": [
            {"id": "codenames", "type": "choice", "label": "Codinomes", "default": "official", "choices": [
                {"id": "official", "label": "Codinomes Oficiais"},
                {"id": "classic", "label": "Codinomes Clássicos", "url": base + "/classic.zip", "version": "1.0"}]},
            {"id": "pt_music", "type": "checkbox", "label": "Música em Português*", "url": base + "/music.zip", "version": "1.0"},
        ],
        "versions": [{"id": "v2", "label": "V2", "version": "2.0", "url": base + "/v2.zip"}]}]}
    cat2 = catalog.parse(doc)
    w.set_catalog(cat2)
    return cat2


def test_options_compute_action():
    cat = catalog.parse({"schema": 1, "games": [{"id": "g", "name": "G",
        "options": [{"id": "m", "type": "checkbox", "label": "M", "url": "http://x/m.zip", "version": "1"}],
        "versions": [{"id": "v1", "version": "1.0", "url": "http://x/b.zip"}]}]})
    g = cat.game("g"); v = g.versions[0]; opts = g.options_for(v)
    assert compute_action(v, None, opts=opts, chosen={"m": "on"})[0] == "install"
    rec = {"version_id": "v1", "version": "1.0", "options": {"m": "off"}, "signature": catalog.signature(v, opts, {"m": "off"})}
    assert compute_action(v, rec, opts=opts, chosen={"m": "off"})[0] == "installed"
    assert compute_action(v, rec, opts=opts, chosen={"m": "on"})[0] == "options"
    v.version = "1.1"
    assert compute_action(v, rec, opts=opts, chosen={"m": "off"})[0] == "update"


def test_options_install_override_uninstall(env):
    w, _, game_dir, blobs, srv = env
    cat = _opts_env(env)
    g = cat.game("p5r"); v = g.versions[0]
    pack = game_dir / "Data" / "PACK.PAK"

    # o painel aparece com menu suspenso + checkbox
    assert w.opts_panel.isVisibleTo(w)
    assert set(w.opts_panel._widgets) == {"codenames", "pt_music"}

    # instala: Codinomes Clássicos + Música PT (pacotes extras por cima da base)
    run_job(w, g, v, game_dir) if False else None
    w._start_job(g, v, game_dir, {"codenames": "classic", "pt_music": "on"})
    wait_idle(w)
    assert pack.read_bytes() == b"V2-CLASSIC-NAMES"              # pacote de codinomes sobrescreve a base
    assert (game_dir / "Sound" / "battle.bin").read_bytes() == b"MUSICA-PT"
    rec = state.get_install("p5r")
    assert rec["options"] == {"codenames": "classic", "pt_music": "on"}
    assert not list(state.download_dir().glob("*.zip"))

    # abrir de novo: painel mostra o que está instalado e o botão diz "instalada"
    w._current_version_id = "v2"; w._show_game(g)
    assert w.opts_panel.chosen() == {"codenames": "classic", "pt_music": "on"}
    assert w.btn_main.text().strip().endswith("INSTALADA")

    # desmarcar música -> "APLICAR OPÇÕES"; aplicar remove o arquivo de música
    w.opts_panel._widgets["pt_music"].setChecked(False)
    assert w.btn_main.text() == "APLICAR OPÇÕES"
    w._on_main_click()
    wait_idle(w)
    assert not (game_dir / "Sound").exists() and pack.read_bytes() == b"V2-CLASSIC-NAMES"
    assert state.get_install("p5r")["options"]["pt_music"] == "off"

    # voltar para Codinomes Oficiais (só a base)
    w.opts_panel._widgets["codenames"].setCurrentIndex(0)
    w._on_main_click()
    wait_idle(w)
    assert pack.read_bytes() == b"V2-TRANSLATED-LONGER" and not (game_dir / "classic_note.txt").exists()

    # desinstalar volta ao original em tudo
    w._on_uninstall()
    wait_idle(w)
    assert pack.read_bytes() == b"ORIGINAL" and not (game_dir / "Sound").exists()
    assert not (game_dir / "Starlight_Backup").exists()


def test_option_without_package_yet_is_blocked():
    cat = catalog.load_bundled()
    g = cat.game("persona-5-royal"); v = g.versions[0]
    v.url, v.available = "http://x/p5r.zip", True
    opts = g.options_for(v)
    assert {o.id for o in opts} == {"codenames", "pt_music"}
    assert compute_action(v, None, opts=opts, chosen={})[0] == "install"          # padrão: Oficiais, sem música
    assert compute_action(v, None, opts=opts, chosen={"pt_music": "on"})[1] == "OPÇÃO AINDA INDISPONÍVEL"
