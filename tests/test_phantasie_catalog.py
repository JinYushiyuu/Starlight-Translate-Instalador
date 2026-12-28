import json
import os

import pytest
import requests

from starlight import phantasie_catalog as pc

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def public_catalog_script():
    return r'''
// Cópia representativa dos dados públicos da Phantasie Translate.
const CATALOG = [
  {
    "id": "jogo-a",
    "title": "Atelier Exemplo",
    "type": "jogo",
    "franchise": "Atelier",
    "status": "traduzido",
    "contentRating": "12",
    "responsavel": "Equipe Exemplo",
    "partnerTeam": "Equipe Exemplo",
    "platforms": ["PC"],
    "cover": "https://media.phantasietranslate.com.br/site/capa.webp",
    "synopsis": "<p>Uma aventura.</p>",
    "commentLegacyEditionId": "ignorado",
    "collection": [{
      "id": "edicao-a",
      "label": "Edição principal",
      "franchise": "Atelier Secundário",
      "year": "2022",
      "latestUpdateDate": "2025-02-01",
      "progress": {"translation": 100, "review": 50},
      "chapters": [{"id": "cap1", "label": "Capítulo 1", "driveEmbedUrl": ""}],
      "downloadOptions": [{"label": "Patch", "url": "https://downloads.example/patch.zip"}]
    }]
  },
  {
    "id": "livro-b",
    "title": "Livro Exemplo",
    "type": "livro",
    "franchise": "Outra",
    "status": "em-breve",
    "contentRating": "L",
    "responsavel": "Phantasie Translate",
    "year": "2024",
    "volumes": [{"id": "v1", "label": "Volume 1", "chapters": []}]
  }
];
'''


@pytest.fixture
def public_config():
    generation = "00000000-0000-4000-8000-000000000001"
    return {
        "pt_catalog_overrides_manifest": json.dumps({"generation": generation, "shardCount": 1}),
        f"pt_catalog_generation_{generation}_001": json.dumps({
            "edited": {"jogo-a": {"title": "Atelier Atualizado", "status": "em-traducao"}},
            "added": [{
                "id": "hq-c",
                "title": "HQ Parceira",
                "type": "hq",
                "franchise": "Outra",
                "status": "traduzido",
                "partnerTeam": "Parceiros",
            }],
            "deleted": ["livro-b"],
        }),
    }


def test_parse_catalog_script_keeps_public_fields_but_excludes_comments(public_catalog_script):
    items = pc.parse_catalog_script(public_catalog_script)

    assert [item["id"] for item in items] == ["jogo-a", "livro-b"]
    assert items[0]["collection"][0]["downloadOptions"][0]["label"] == "Patch"
    assert "commentLegacyEditionId" not in items[0]


def test_public_overrides_merge_edits_additions_and_deletions(public_catalog_script, public_config):
    items = pc.merge_public_overrides(pc.parse_catalog_script(public_catalog_script), public_config)

    assert [item["id"] for item in items] == ["jogo-a", "hq-c"]
    assert items[0]["title"] == "Atelier Atualizado"
    assert items[0]["collection"][0]["id"] == "edicao-a"


def test_catalog_filters_search_facets_and_sort(public_catalog_script):
    items = pc.parse_catalog_script(public_catalog_script)

    assert [item["id"] for item in pc.filter_catalog(items, query="equipe exemplo")] == ["jogo-a"]
    assert pc.filter_catalog(items, item_type="livro", rating="L") == []
    assert [item["id"] for item in pc.filter_catalog(items, franchise="atelier", status="traduzido")] == ["jogo-a"]
    assert pc.filter_catalog(items, responsible="desconhecido") == []
    assert [item["id"] for item in pc.filter_catalog(items, responsible="Equipe Exemplo")] == ["jogo-a"]
    assert [item["id"] for item in pc.filter_catalog(items, sort="year-desc")] == ["jogo-a"]
    assert [item["id"] for item in pc.filter_catalog(items, query="edição principal")] == ["jogo-a"]
    assert [item["id"] for item in pc.filter_catalog(items, franchise="atelier secundário")] == ["jogo-a"]


def test_game_filter_excludes_non_games_from_all_search_and_facets():
    items = [
        {"id": "game", "title": "Jogo Exemplo", "type": "jogo", "franchise": "Atelier"},
        {"id": "manga", "title": "Manga Exemplo", "type": "manga", "franchise": "Atelier"},
        {"id": "book", "title": "Livro Exemplo", "tipo": "livro", "status": "traduzido"},
        {"id": "comic", "title": "HQ Exemplo", "type": "hq"},
        {"id": "unknown", "title": "Outro tipo"},
    ]

    assert [item["id"] for item in pc.game_items(items)] == ["game"]
    assert [item["id"] for item in pc.filter_catalog(items)] == ["game"]
    assert pc.filter_catalog(items, query="Manga") == []
    assert pc.filter_catalog(items, franchise="Atelier", item_type="manga") == []


def test_external_and_image_links_are_https_and_scoped():
    assert pc.safe_external_url("https://www.example.com/projeto") == "https://www.example.com/projeto"
    assert pc.safe_external_url("http://www.example.com/projeto") == ""
    assert pc.safe_external_url("javascript:alert(1)") == ""
    assert pc.safe_image_url("https://media.phantasietranslate.com.br/site/a.webp")
    assert not pc.safe_image_url("https://elsewhere.example/a.webp")


def test_public_catalog_uses_local_cache_when_network_is_offline(
    public_catalog_script, tmp_path, monkeypatch
):
    monkeypatch.setenv("STARLIGHT_CACHE_DIR", str(tmp_path / "cache"))

    class Response:
        url = pc.CATALOG_URL
        headers = {"Content-Type": "text/javascript; charset=utf-8"}

        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size):
            yield self.body.encode("utf-8")

        def close(self):
            return None

    monkeypatch.setattr(pc, "_get_response", lambda *_args, **_kwargs: Response(public_catalog_script))
    monkeypatch.setattr(pc, "_public_config", lambda _timeout: ({}, ""))
    saved = pc.load_public_catalog()
    assert saved.source == "online" and [item["id"] for item in saved.items] == ["jogo-a"]

    def offline(*_args, **_kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(pc, "_get_response", offline)
    fallback = pc.load_public_catalog()
    assert fallback.source == "cache"
    assert [item["id"] for item in fallback.items] == ["jogo-a"]
    assert "ConnectionError" in fallback.warning


def test_catalog_explorer_shows_project_details_without_comment_controls(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QLabel

    from starlight.ui import catalog_explorer
    from starlight.ui.catalog_explorer import CatalogExplorer

    app = QApplication.instance() or QApplication([])
    widget = CatalogExplorer()
    widget._set_snapshot(pc.PublicCatalog(
        items=[{
            "id": "projeto",
            "title": "Projeto de teste",
            "type": "jogo",
            "status": "em-traducao",
            "contentRating": "12",
            "responsavel": "Equipe Exemplo",
            "progress": {"translation": 50},
            "synopsis": "<p>Sinopse pública.</p>",
            "chapters": [{"id": "cap1", "label": "Capítulo 1", "driveEmbedUrl": ""}],
            "commentLegacyEditionId": "não exibir",
        }],
        source="cache",
    ))
    text = "\n".join(label.text() for label in widget.findChildren(QLabel))

    assert "Projeto de teste" in text
    assert "Em tradução" in text
    assert "Equipe Exemplo" in text
    assert "50%" in text
    assert "Capítulo 1" in text
    assert "não exibir" not in text
    assert "comentário" not in text.casefold()

    monkeypatch.setattr(catalog_explorer, "run_task", lambda *_args, **_kwargs: None)
    widget._show_item({
        "id": "com-imagem",
        "title": "Projeto com imagem",
        "cover": "https://media.phantasietranslate.com.br/site/capa.webp",
    })
    assert widget.gallery_status is not None
    widget._show_item({"id": "sem-imagem", "title": "Projeto sem imagem"})
    assert widget.gallery_status is None
    widget.close()
    assert app is not None


def test_catalog_explorer_keeps_only_games_in_search_and_facets():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from starlight.ui.catalog_explorer import CatalogExplorer

    app = QApplication.instance() or QApplication([])
    widget = CatalogExplorer()
    widget._set_snapshot(pc.PublicCatalog(items=[
        {"id": "game", "title": "Jogo Exemplo", "type": "jogo", "franchise": "Atelier"},
        {"id": "manga", "title": "Manga Exemplo", "type": "manga", "franchise": "Atelier"},
        {"id": "book", "title": "Livro Exemplo", "type": "livro"},
        {"id": "comic", "title": "HQ Exemplo", "type": "hq"},
        {"id": "other", "title": "Outro tipo", "type": "curso"},
    ]))

    assert [item["id"] for item in widget._items] == ["game"]
    assert [item["id"] for item in widget._results] == ["game"]
    assert widget.type_filter.count() == 2
    assert widget.type_filter.itemData(1) == "jogo"
    assert widget.count.text() == "1 de 1 jogos"
    widget.search.setText("Livro")
    assert widget._results == []
    widget.close()
    assert app is not None
