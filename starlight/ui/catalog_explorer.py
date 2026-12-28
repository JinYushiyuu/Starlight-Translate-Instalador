"""Interface Qt para navegar pelo catálogo público da Phantasie Translate."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import catalog as installer_catalog
from .. import phantasie_catalog as public_catalog
from .. import project_gallery
from . import style
from .tasks import run_task

TYPE_LABELS = {
    "jogo": "Jogo",
}
STATUS_LABELS = {
    "em-breve": "Em Breve",
    "em-traducao": "Em tradução",
    "traduzido": "Traduzido",
}
FIELD_LABELS = {
    "franchise": "Franquia",
    "platforms": "Plataforma",
    "emulatorConsole": "Sistema / console",
    "gameRuntime": "Sistema",
    "year": "Ano de lançamento",
    "releaseDate": "Data de lançamento",
    "translationReleaseDate": "Data de lançamento da tradução",
    "latestUpdateDate": "Última atualização",
    "updatedAt": "Atualizado em",
    "updateNote": "Nota de atualização",
    "responsavel": "Responsável",
    "partnerTeam": "Equipe / parceiro",
    "partnerLink": "Página da equipe / parceiro",
    "contentRating": "Classificação indicativa",
    "credits": "Créditos",
    "customCredits": "Créditos adicionais",
    "downloadOptions": "Downloads",
    "buyLink": "Página oficial do jogo / obra",
    "synopsis": "Sinopse",
    "progress": "Progresso",
    "hasDubbing": "Dublagem",
    "volume": "Volume",
    "chapters": "Capítulos e leitura online",
    "romDriveLink": "Download da ROM",
    "playOnline": "Jogar online",
    "media": "Imagens e mídia",
    "buyLinkNote": "Informação do link de compra",
    "buyLabelText": "Texto do link de compra",
    "buyCtaText": "Ação de compra",
    "buyAffiliateDisclosure": "Aviso de link afiliado",
    "onlinePlayLabel": "Jogar online",
    "khuxPublicPlay": "Jogar online",
}
SORT_OPTIONS = (
    ("Título: A–Z", "title-az"),
    ("Título: Z–A", "title-za"),
    ("Franquia: A–Z", "franchise-az"),
    ("Franquia: Z–A", "franchise-za"),
    ("Ano de lançamento: crescente", "year-asc"),
    ("Ano de lançamento: mais recente", "year-desc"),
    ("Data da tradução: mais antiga", "translation-date-asc"),
    ("Data da tradução: mais recente", "translation-date-desc"),
)


class _PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"br", "p", "div", "li", "blockquote"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag.lower() in {"p", "div", "li", "blockquote"}:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def _plain_text(value: str) -> str:
    parser = _PlainHTML()
    parser.feed(str(value or ""))
    return " ".join(" ".join("".join(parser.parts).split()).split())


def _display_status(status: str) -> str:
    return STATUS_LABELS.get(status, status.replace("-", " ").capitalize() if status else "")


def _display_value(value, key: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    if isinstance(value, list):
        return ", ".join(_display_value(entry) for entry in value if entry is not None)
    if isinstance(value, dict):
        return "; ".join(
            f"{FIELD_LABELS.get(str(name), str(name).replace('_', ' ').capitalize())}: {_display_value(entry, str(name))}"
            for name, entry in value.items()
            if entry not in (None, "", [], {})
        )
    text = str(value).strip()
    if key in {"synopsis", "updateNote"} or ("<" in text and ">" in text):
        return _plain_text(text)
    return text


def _image_urls(item: dict) -> list[str]:
    found = []

    def add(value):
        url = public_catalog.safe_image_url(value)
        if url and url not in found:
            found.append(url)

    def walk(record):
        if not isinstance(record, dict):
            return
        for key in ("cover", "titleImage", "customBg", "buyImageLeft", "buyImageRight"):
            add(record.get(key))
        media = record.get("media")
        if isinstance(media, list):
            for value in media:
                add(value)
        for key in ("collection", "volumes"):
            children = record.get(key)
            if isinstance(children, list):
                for child in children:
                    walk(child)

    walk(item)
    return found


def _link_values(item: dict) -> list[tuple[str, str]]:
    links = [(f"Página oficial: {item.get('title', 'Projeto')}", public_catalog.official_item_url(item))]

    def add(label, value):
        url = public_catalog.safe_external_url(value)
        if url:
            links.append((label, url))

    def walk(record, prefix=""):
        if not isinstance(record, dict):
            return
        for key, label in (
            ("buyLink", "Página oficial do jogo / obra"),
            ("partnerLink", "Página da equipe / parceiro"),
            ("romDriveLink", "Download / ROM"),
        ):
            if record.get(key):
                add(f"{prefix}{label}", record[key])
        team = record.get("partnerTeam")
        if isinstance(team, dict) and team.get("link"):
            add(f"{prefix}Página da equipe / parceiro", team["link"])
        for key, value in record.items():
            if isinstance(value, str) and key.casefold().endswith(("url", "link")):
                add(
                    f"{prefix}{FIELD_LABELS.get(key, key.replace('_', ' ').capitalize())}",
                    value,
                )
        for option in record.get("downloadOptions") or []:
            if isinstance(option, dict):
                add(f"{prefix}Download: {option.get('label') or 'Arquivo'}", option.get("url"))
        for chapter in record.get("chapters") or []:
            if isinstance(chapter, dict):
                add(f"{prefix}Leitura: {chapter.get('label') or 'Capítulo'}", chapter.get("driveEmbedUrl"))
        media = record.get("media") or []
        if isinstance(media, list):
            for entry in media:
                if isinstance(entry, str) and not public_catalog.safe_image_url(entry):
                    add(f"{prefix}Mídia", entry)
        for key in ("collection", "volumes"):
            for edition in record.get(key) or []:
                if isinstance(edition, dict):
                    walk(edition, f"{edition.get('label') or 'Edição'} · ")

    walk(item)
    seen = set()
    return [(label, url) for label, url in links if url and not (url in seen or seen.add(url))]


def _progress_text(progress: dict) -> str:
    labels = {
        "translation": "Tradução",
        "review": "Revisão",
        "textures": "Texturas",
        "dubbing": "Dublagem",
    }
    result = []
    for key, raw in progress.items():
        try:
            percent = float(raw)
        except (TypeError, ValueError):
            continue
        result.append(f"{labels.get(key, key.replace('_', ' ').capitalize())}: {percent:g}%")
    return " · ".join(result)


class CatalogExplorer(QWidget):
    """Catálogo navegável; a lista e os detalhes funcionam sem autenticação."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[dict] = []
        self._results: list[dict] = []
        self._current_item_id = ""
        self._refreshing = False
        self._image_labels: dict[str, QLabel] = {}
        self._gallery_buttons: list[QToolButton] = []
        self._active_image_urls: list[str] = []
        self.gallery_status: QLabel | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        heading = QHBoxLayout()
        title = QLabel("Catálogo Phantasie Translate")
        title.setStyleSheet("font-size: 19px; font-weight: 700;")
        self.status = QLabel("Preparando catálogo...")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        self.status.setAccessibleName("Estado da atualização do catálogo")
        self.refresh_button = QPushButton("Atualizar catálogo")
        self.refresh_button.setCursor(Qt.PointingHandCursor)
        self.refresh_button.clicked.connect(lambda: self.refresh_async(manual=True))
        heading.addWidget(title)
        heading.addWidget(self.status, 1)
        heading.addWidget(self.refresh_button)
        root.addLayout(heading)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar jogo por título, franquia, status ou responsável...")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Buscar no catálogo")
        self.search.textChanged.connect(self._apply_filters)
        root.addWidget(self.search)

        filters = QHBoxLayout()
        self.type_filter = self._combo("Tipo")
        self.franchise_filter = self._combo("Franquia")
        self.rating_filter = self._combo("Classificação")
        self.status_filter = self._combo("Status")
        self.responsible_filter = self._combo("Responsável")
        self.sort_filter = self._combo("Ordenação")
        for combo in (
            self.type_filter,
            self.franchise_filter,
            self.rating_filter,
            self.status_filter,
            self.responsible_filter,
            self.sort_filter,
        ):
            combo.currentIndexChanged.connect(self._apply_filters)
            filters.addWidget(combo, 1)
        self.clear_button = QPushButton("Limpar")
        self.clear_button.setToolTip("Remover busca e filtros")
        self.clear_button.clicked.connect(self._clear_filters)
        filters.addWidget(self.clear_button)
        root.addLayout(filters)

        self.count = QLabel("0 jogos")
        self.count.setTextFormat(Qt.PlainText)
        self.count.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        root.addWidget(self.count)

        splitter = QSplitter(Qt.Horizontal)
        self.results_list = QListWidget()
        self.results_list.setMinimumWidth(250)
        self.results_list.setMaximumWidth(360)
        self.results_list.setAccessibleName("Jogos do catálogo")
        self.results_list.currentRowChanged.connect(self._select_row)
        splitter.addWidget(self.results_list)

        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.detail_scroll.setMinimumWidth(440)
        self.detail = QWidget()
        self.detail.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.detail_layout = QVBoxLayout(self.detail)
        self.detail_layout.setContentsMargins(20, 18, 20, 22)
        self.detail_layout.setSpacing(12)
        self.detail_scroll.setWidget(self.detail)
        splitter.addWidget(self.detail_scroll)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(6 * 60 * 60 * 1000)
        self._refresh_timer.timeout.connect(lambda: self.refresh_async(manual=False))

        cached = public_catalog.load_cached_catalog()
        if cached:
            self._set_snapshot(cached)
        else:
            self._set_empty_detail("Os projetos públicos serão carregados ao iniciar a atualização.")

    @staticmethod
    def _combo(label: str) -> QComboBox:
        combo = QComboBox()
        combo.setAccessibleName(label)
        combo.setMinimumWidth(105)
        return combo

    def start_auto_refresh(self) -> None:
        self._refresh_timer.start()
        self.refresh_async(manual=False)

    def refresh_async(self, manual: bool = False) -> None:
        if self._refreshing:
            if manual:
                self.status.setText("A atualização do catálogo já está em andamento.")
            return
        self._refreshing = True
        self.refresh_button.setEnabled(False)
        self.status.setText("Atualizando os dados públicos do catálogo...")

        def done(snapshot):
            self._refreshing = False
            self.refresh_button.setEnabled(True)
            self._set_snapshot(snapshot)

        def failed(error):
            self._refreshing = False
            self.refresh_button.setEnabled(True)
            self.status.setText(str(error))
            if not self._items:
                self._set_empty_detail("Catálogo indisponível. Verifique a conexão e tente atualizar novamente.")

        run_task(
            lambda _emit: public_catalog.load_public_catalog(),
            on_done=done,
            on_fail=failed,
        )

    def _set_snapshot(self, snapshot: public_catalog.PublicCatalog) -> None:
        selected_id = self._current_item_id
        self._items = public_catalog.game_items(snapshot.items)
        count = len(self._items)
        if snapshot.source == "cache":
            label = f"Offline · usando cache local ({count} jogos)"
        else:
            label = f"Online · {count} jogos"
        if snapshot.updated:
            label += f" · atualizado em {snapshot.updated[:10]}"
        if snapshot.warning:
            label += f" · {snapshot.warning}"
        self.status.setText(label)
        self._update_facets()
        self._apply_filters()
        if selected_id:
            row = next((i for i, item in enumerate(self._results) if item.get("id") == selected_id), -1)
            if row >= 0:
                self.results_list.setCurrentRow(row)

    def _update_facets(self) -> None:
        options = (
            (self.type_filter, "Todos os jogos", ["jogo"], lambda value: TYPE_LABELS.get(value, value)),
            (self.franchise_filter, "Todas as franquias", sorted(
                {
                    franchise for item in self._items
                    for franchise in public_catalog.franchises_for(item)
                },
                key=str.casefold,
            ), None),
            (self.rating_filter, "Todas as classificações", sorted(
                {public_catalog.rating_for(item) for item in self._items if public_catalog.rating_for(item)},
                key=lambda value: (not value.isdigit(), int(value) if value.isdigit() else value.casefold()),
            ), lambda value: f"{value} anos" if value.isdigit() else ("Livre" if value == "L" else value)),
            (self.status_filter, "Todos os status", sorted(
                {str(item.get("status") or "") for item in self._items if item.get("status")},
                key=str.casefold,
            ), _display_status),
            (self.responsible_filter, "Todos os responsáveis", sorted(
                {
                    responsible for item in self._items
                    for responsible in public_catalog.responsible_names(item)
                },
                key=str.casefold,
            ), None),
        )
        for combo, first, values, display in options:
            selected = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(first, "")
            for value in values:
                combo.addItem(display(value) if display else value, value)
            index = combo.findData(selected)
            combo.setCurrentIndex(max(0, index))
            combo.blockSignals(False)

        selected_sort = self.sort_filter.currentData() or "title-az"
        self.sort_filter.blockSignals(True)
        self.sort_filter.clear()
        for label, value in SORT_OPTIONS:
            self.sort_filter.addItem(label, value)
        self.sort_filter.setCurrentIndex(max(0, self.sort_filter.findData(selected_sort)))
        self.sort_filter.blockSignals(False)

    def _apply_filters(self, *_args) -> None:
        self._results = public_catalog.filter_catalog(
            self._items,
            query=self.search.text(),
            item_type=self.type_filter.currentData() or "",
            franchise=self.franchise_filter.currentData() or "",
            rating=self.rating_filter.currentData() or "",
            status=self.status_filter.currentData() or "",
            responsible=self.responsible_filter.currentData() or "",
            sort=self.sort_filter.currentData() or "title-az",
        )
        previous = self._current_item_id
        self.results_list.blockSignals(True)
        self.results_list.clear()
        for item in self._results:
            status = _display_status(str(item.get("status") or ""))
            item_type = TYPE_LABELS.get(str(item.get("type") or ""), str(item.get("type") or ""))
            description = " · ".join(part for part in (item_type, status, str(item.get("franchise") or "")) if part)
            row = QListWidgetItem(f"{item.get('title') or 'Sem título'}\n{description}")
            row.setData(Qt.UserRole, item.get("id"))
            cover = public_catalog.safe_image_url(item.get("cover"))
            cached = installer_catalog.local_image(cover) if cover else None
            if cached:
                row.setIcon(QIcon(style.rounded_icon(style.load_pixmap(cached), 38)))
            self.results_list.addItem(row)
        self.count.setText(f"{len(self._results)} de {len(self._items)} jogos")
        if not self._results:
            self._current_item_id = ""
            self._set_empty_detail("Nenhum projeto corresponde à busca e aos filtros selecionados.")
        else:
            row = next((i for i, item in enumerate(self._results) if item.get("id") == previous), 0)
            self.results_list.setCurrentRow(row)
        self.results_list.blockSignals(False)
        if self._results:
            self._select_row(self.results_list.currentRow())

    def _clear_filters(self) -> None:
        self.search.clear()
        for combo in (
            self.type_filter,
            self.franchise_filter,
            self.rating_filter,
            self.status_filter,
            self.responsible_filter,
        ):
            combo.setCurrentIndex(0)
        self.sort_filter.setCurrentIndex(0)

    def _select_row(self, row: int) -> None:
        if 0 <= row < len(self._results):
            self._show_item(self._results[row])

    def _clear_detail(self) -> None:
        self._image_labels.clear()
        self._gallery_buttons.clear()
        self._active_image_urls = []
        self.gallery_status = None
        while self.detail_layout.count():
            item = self.detail_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _set_empty_detail(self, message: str) -> None:
        self._clear_detail()
        label = QLabel(message)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet(f"color: {style.MUTED}; font-size: 14px; padding: 48px;")
        self.detail_layout.addWidget(label)
        self.detail_layout.addStretch(1)

    def _section(self, title: str) -> QLabel:
        label = QLabel(title.upper())
        label.setStyleSheet(f"color: {style.CYAN}; font-size: 11px; font-weight: 700;")
        self.detail_layout.addWidget(label)
        return label

    def _text_block(self, title: str, value) -> None:
        text = _display_value(value, title)
        if not text:
            return
        label = QLabel(f"{title}: {text}")
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        label.setStyleSheet(f"color: {style.SOFT}; font-size: 12px;")
        self.detail_layout.addWidget(label)

    def _show_item(self, item: dict) -> None:
        self._current_item_id = str(item.get("id") or "")
        self._clear_detail()
        title = str(item.get("title") or "Projeto")
        cover_url = public_catalog.safe_image_url(item.get("cover"))
        banner_url = public_catalog.safe_image_url(item.get("customBg") or item.get("titleImage"))
        top = QHBoxLayout()
        cover = QLabel("Capa indisponível")
        cover.setAlignment(Qt.AlignCenter)
        cover.setFixedSize(132, 184)
        cover.setWordWrap(True)
        cover.setStyleSheet(f"background: {style.PANEL}; color: {style.MUTED}; border-radius: 4px;")
        if cover_url:
            self._image_labels[cover_url] = cover
        top.addWidget(cover, 0, Qt.AlignTop)

        headline = QVBoxLayout()
        heading = QLabel(title)
        heading.setWordWrap(True)
        heading.setTextFormat(Qt.PlainText)
        heading.setStyleSheet("font-size: 23px; font-weight: 700;")
        headline.addWidget(heading)
        tags = [
            TYPE_LABELS.get(str(item.get("type") or ""), str(item.get("type") or "")),
            _display_status(str(item.get("status") or "")),
        ]
        if item.get("franchise"):
            tags.append(str(item["franchise"]))
        if item.get("contentRating"):
            rating = str(item["contentRating"])
            tags.append(f"Classificação {rating} anos" if rating.isdigit() else f"Classificação {rating}")
        elif public_catalog.rating_for(item):
            rating = public_catalog.rating_for(item)
            tags.append(f"Classificação {rating} anos" if rating.isdigit() else f"Classificação {rating}")
        tag_label = QLabel("   •   ".join(tag for tag in tags if tag))
        tag_label.setWordWrap(True)
        tag_label.setTextFormat(Qt.PlainText)
        tag_label.setStyleSheet(f"color: {style.CYAN}; font-size: 12px; font-weight: 600;")
        headline.addWidget(tag_label)
        for key in ("platforms", "emulatorConsole", "responsavel", "partnerTeam", "year"):
            if item.get(key):
                self._text_block_inline(headline, FIELD_LABELS.get(key, key), item[key])
        progress = item.get("progress")
        if isinstance(progress, dict):
            text = _progress_text(progress)
            if text:
                self._text_block_inline(headline, "Progresso", text)
        official = QToolButton()
        official.setText("Abrir página oficial do projeto")
        official.setToolButtonStyle(Qt.ToolButtonTextOnly)
        official.setCursor(Qt.PointingHandCursor)
        official.clicked.connect(lambda: self._open_url(public_catalog.official_item_url(item)))
        headline.addWidget(official, 0, Qt.AlignLeft)
        headline.addStretch(1)
        top.addLayout(headline, 1)
        self.detail_layout.addLayout(top)

        if banner_url:
            banner = QLabel("Imagem de capa / banner")
            banner.setAlignment(Qt.AlignCenter)
            banner.setMinimumHeight(150)
            banner.setMaximumHeight(260)
            banner.setStyleSheet(f"background: {style.PANEL}; color: {style.MUTED};")
            self._image_labels[banner_url] = banner
            self.detail_layout.addWidget(banner)

        self._section("Informações")
        for key in (
            "synopsis", "platforms", "emulatorConsole", "gameRuntime",
            "franchise", "year", "releaseDate", "translationReleaseDate", "latestUpdateDate",
            "updatedAt", "updateNote", "responsavel", "partnerTeam", "hasDubbing",
            "playOnline", "onlinePlayLabel", "khuxPublicPlay", "buyLabelText",
            "buyCtaText", "buyLinkNote", "buyAffiliateDisclosure",
        ):
            if item.get(key) not in (None, "", [], {}):
                self._text_block(FIELD_LABELS.get(key, key), item[key])
        if item.get("volume"):
            self._text_block("Volume", item["volume"])
        self._render_chapter_names(item.get("chapters"), self.detail_layout)
        if public_catalog.rating_for(item):
            rating = public_catalog.rating_for(item)
            self._text_block(
                "Classificação indicativa",
                f"{rating} anos" if rating.isdigit() else rating,
            )
        if isinstance(progress, dict):
            text = _progress_text(progress)
            if text:
                self._text_block("Progresso", text)
        self._render_credits(item.get("credits"), "Créditos")
        self._render_credits(item.get("customCredits"), "Créditos adicionais")

        self._render_editions(item.get("collection"), "Jogos / edições da coletânea")
        self._render_editions(item.get("volumes"), "Volumes / edições")
        self._render_links(item)
        self._render_gallery(item)
        self.detail_layout.addStretch(1)
        self._load_images(item)

    @staticmethod
    def _text_block_inline(layout: QVBoxLayout, title: str, value) -> None:
        label = QLabel(f"{title}: {_display_value(value, title)}")
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        label.setStyleSheet(f"color: {style.SOFT}; font-size: 12px;")
        layout.addWidget(label)

    def _render_credits(self, credits, heading: str) -> None:
        if not credits:
            return
        values = _display_value(credits)
        if values:
            self._text_block(heading, values)

    def _render_editions(self, entries, heading: str) -> None:
        if not isinstance(entries, list) or not entries:
            return
        self._section(heading)
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            card = QFrame()
            card.setStyleSheet(f"QFrame {{ background: {style.PANEL}; border: 1px solid #252a34; border-radius: 5px; }}")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(12, 10, 12, 10)
            title = QLabel(str(entry.get("label") or "Edição"))
            title.setWordWrap(True)
            title.setTextFormat(Qt.PlainText)
            title.setStyleSheet("font-size: 14px; font-weight: 700;")
            layout.addWidget(title)
            meta = []
            if entry.get("status"):
                meta.append(_display_status(str(entry["status"])))
            if entry.get("year"):
                meta.append(f"Ano: {entry['year']}")
            if entry.get("contentRating"):
                meta.append(f"Classificação: {entry['contentRating']}")
            if meta:
                self._add_text(layout, " · ".join(meta))
            for key in (
                "synopsis", "translationReleaseDate", "latestUpdateDate", "updatedAt",
                "updateNote", "progress", "franchise", "platforms", "emulatorConsole",
                "gameRuntime", "responsavel", "partnerTeam", "hasDubbing",
                "playOnline", "onlinePlayLabel", "khuxPublicPlay", "buyLabelText",
                "buyCtaText", "buyLinkNote", "buyAffiliateDisclosure", "volume",
            ):
                if entry.get(key) not in (None, "", [], {}):
                    value = _progress_text(entry[key]) if key == "progress" and isinstance(entry[key], dict) else entry[key]
                    self._add_text(layout, f"{FIELD_LABELS.get(key, key)}: {_display_value(value, key)}")
            for key in ("credits", "customCredits"):
                if entry.get(key):
                    self._add_text(layout, f"{FIELD_LABELS.get(key, key)}: {_display_value(entry[key])}")
            self._render_chapter_names(entry.get("chapters"), layout)
            self._render_edition_links(layout, entry)
            self.detail_layout.addWidget(card)

    def _render_chapter_names(self, chapters, layout: QVBoxLayout) -> None:
        if not isinstance(chapters, list) or not chapters:
            return
        names = []
        for chapter in chapters:
            if not isinstance(chapter, dict):
                continue
            label = str(chapter.get("label") or chapter.get("id") or "Capítulo")
            names.append(f"{label} (leitura online)" if public_catalog.safe_external_url(chapter.get("driveEmbedUrl")) else label)
        if names:
            text = "Capítulos: " + " · ".join(names)
            if layout is self.detail_layout:
                self._text_block("Capítulos e leitura online", text.removeprefix("Capítulos: "))
            else:
                self._add_text(layout, text)

    @staticmethod
    def _add_text(layout: QVBoxLayout, text: str) -> None:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        label.setStyleSheet(f"color: {style.SOFT}; font-size: 12px;")
        layout.addWidget(label)

    def _render_edition_links(self, layout: QVBoxLayout, entry: dict) -> None:
        links = []
        for option in entry.get("downloadOptions") or []:
            if isinstance(option, dict):
                url = public_catalog.safe_external_url(option.get("url"))
                if url:
                    links.append((f"Download: {option.get('label') or 'Arquivo'}", url))
        for chapter in entry.get("chapters") or []:
            if isinstance(chapter, dict):
                url = public_catalog.safe_external_url(chapter.get("driveEmbedUrl"))
                if url:
                    links.append((f"Leitura: {chapter.get('label') or 'Capítulo'}", url))
        for label, key in (("Página oficial da edição", "buyLink"), ("Equipe / parceiro", "partnerLink")):
            url = public_catalog.safe_external_url(entry.get(key))
            if url:
                links.append((label, url))
        for label, url in links:
            self._add_link_button(layout, label, url)

    def _render_links(self, item: dict) -> None:
        links = _link_values(item)
        if not links:
            return
        self._section("Links e downloads")
        for label, url in links:
            button = QPushButton(label)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(url)
            button.setStyleSheet(
                f"QPushButton {{ text-align: left; color: {style.CYAN}; background: {style.PANEL}; }}"
                f"QPushButton:hover {{ background: {style.CARD}; }}"
            )
            button.clicked.connect(lambda checked=False, target=url: self._open_url(target))
            self.detail_layout.addWidget(button)

    def _render_gallery(self, item: dict) -> None:
        urls = _image_urls(item)
        if not urls:
            return
        self._active_image_urls = urls
        self._section("Imagens e mídia")
        self.gallery_status = QLabel("Imagens disponíveis online; carregando em segundo plano...")
        self.gallery_status.setWordWrap(True)
        self.gallery_status.setStyleSheet(f"color: {style.MUTED}; font-size: 11px;")
        self.detail_layout.addWidget(self.gallery_status)
        self.gallery = QWidget()
        grid = QGridLayout(self.gallery)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for index, url in enumerate(urls):
            button = QToolButton()
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setText(f"Imagem {index + 1}")
            button.setIconSize(QSize(190, 110))
            button.setFixedSize(210, 145)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet(
                f"QToolButton {{ background: {style.PANEL}; border: 1px solid #343d4b; border-radius: 4px; }}"
                f"QToolButton:hover {{ border-color: {style.CYAN}; }}"
            )
            button.clicked.connect(lambda checked=False, target=url: self._open_image(target))
            grid.addWidget(button, index // 3, index % 3)
            self._gallery_buttons.append(button)
        self.detail_layout.addWidget(self.gallery)

    @staticmethod
    def _add_link_button(layout: QVBoxLayout, label: str, url: str) -> None:
        button = QPushButton(label)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda checked=False, target=url: QDesktopServices.openUrl(QUrl(target)))
        layout.addWidget(button)

    @staticmethod
    def _open_url(url: str) -> None:
        if public_catalog.safe_external_url(url):
            QDesktopServices.openUrl(QUrl(url))

    def _open_image(self, url: str) -> None:
        path = installer_catalog.local_image(url)
        if not path:
            return
        pixmap = self._pixmap(path)
        if pixmap.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Imagem do projeto")
        dialog.resize(960, 640)
        layout = QVBoxLayout(dialog)
        preview = QLabel()
        preview.setAlignment(Qt.AlignCenter)
        preview.setPixmap(pixmap.scaled(920, 570, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        layout.addWidget(preview)
        dialog.exec()

    def _load_images(self, item: dict) -> None:
        item_id = self._current_item_id
        missing = [
            url for url in self._image_labels
            if installer_catalog.local_image(url) is None
        ]
        gallery_missing = [
            url for url in _image_urls(item)
            if installer_catalog.local_image(url) is None
        ]
        urls = list(dict.fromkeys(missing + gallery_missing))
        self._apply_cached_images()
        if not urls:
            if self.gallery_status:
                self.gallery_status.setText("Imagens carregadas do cache local.")
            return

        def work(_emit):
            with ThreadPoolExecutor(max_workers=4) as pool:
                return list(pool.map(public_catalog.cache_public_image, urls))

        def done(_results):
            if item_id != self._current_item_id:
                return
            self._apply_cached_images()
            loaded = sum(installer_catalog.local_image(url) is not None for url in _image_urls(item))
            if self.gallery_status:
                self.gallery_status.setText(
                    f"{loaded} imagem(ns) carregada(s) · imagens remotas são armazenadas em cache local."
                    if loaded else "As imagens não puderam ser carregadas; os detalhes e links continuam disponíveis."
                )
            self._update_list_icons()

        def failed(_error):
            if item_id == self._current_item_id and self.gallery_status:
                self.gallery_status.setText("Não foi possível carregar imagens; os dados e links continuam disponíveis offline.")

        run_task(work, on_done=done, on_fail=failed)

    def _apply_cached_images(self) -> None:
        for url, label in tuple(self._image_labels.items()):
            path = installer_catalog.local_image(url)
            if not path:
                continue
            pixmap = self._pixmap(path)
            if pixmap.isNull():
                continue
            pixmap = pixmap.scaled(label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            label.setText("")
            label.setPixmap(pixmap)
        for index, button in enumerate(self._gallery_buttons):
            urls = getattr(self, "_active_image_urls", [])
            if index >= len(urls):
                break
            path = installer_catalog.local_image(urls[index])
            if path:
                pixmap = self._pixmap(path)
                if not pixmap.isNull():
                    button.setIcon(QIcon(pixmap))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_cached_images)

    @staticmethod
    def _pixmap(path) -> QPixmap:
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            return pixmap
        try:
            converted = project_gallery.to_png_bytes(path.read_bytes())
        except OSError:
            return pixmap
        if converted:
            pixmap.loadFromData(converted)
        return pixmap

    def _update_list_icons(self) -> None:
        for index, item in enumerate(self._results):
            url = public_catalog.safe_image_url(item.get("cover"))
            path = installer_catalog.local_image(url) if url else None
            if path:
                self.results_list.item(index).setIcon(
                    QIcon(style.rounded_icon(style.load_pixmap(path), 38))
                )
