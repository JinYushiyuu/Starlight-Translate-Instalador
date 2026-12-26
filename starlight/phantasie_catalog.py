"""Leitura do catálogo público da Phantasie Translate, com cache offline."""
from __future__ import annotations

import copy
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from . import app_config, catalog as installer_catalog, paths

SITE_BASE = "https://www.phantasietranslate.com.br"
CATALOG_URL = f"{SITE_BASE}/js/data.js"
PUBLIC_CONFIG_URL = f"{SITE_BASE}/api/site-config"
PUBLIC_CONFIG_SNAPSHOT_URL = "https://media.phantasietranslate.com.br/snapshots/site-config-public.json"
ALLOWED_IMAGE_HOSTS = {"media.phantasietranslate.com.br", "www.phantasietranslate.com.br"}
MAX_CATALOG_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_OVERRIDE_SHARDS = 20
_CACHE_SCHEMA = 1


@dataclass
class PublicCatalog:
    items: list[dict]
    source: str = "online"
    updated: str = ""
    warning: str = ""


class CatalogUnavailable(RuntimeError):
    """A rede falhou e não existe uma cópia local utilizável."""


def game_items(items: list[dict]) -> list[dict]:
    """Keep only explicitly classified games in the integrated catalog."""
    return [
        item for item in items
        if isinstance(item, dict)
        and str(item.get("type") or item.get("tipo") or "").strip().casefold() == "jogo"
        and not item.get("archived")
    ]


def _find_array_end(source: str, start: int) -> int:
    depth = 0
    quote = ""
    escaped = False
    line_comment = False
    block_comment = False
    index = start
    while index < len(source):
        char = source[index]
        following = source[index + 1] if index + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and following == "/":
                block_comment = False
                index += 1
        elif quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
        elif char == "/" and following == "/":
            line_comment = True
            index += 1
        elif char == "/" and following == "*":
            block_comment = True
            index += 1
        elif char in ("'", '"', "`"):
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise ValueError("O array CATALOG do site está incompleto.")


def _without_comment_fields(value):
    if isinstance(value, list):
        return [_without_comment_fields(entry) for entry in value]
    if isinstance(value, dict):
        return {
            key: _without_comment_fields(entry)
            for key, entry in value.items()
            if "comment" not in str(key).casefold()
        }
    return value


def parse_catalog_script(source: str) -> list[dict]:
    """Interpreta o array JSON CATALOG publicado em js/data.js."""
    match = re.search(r"\b(?:const|let|var)\s+CATALOG\s*=\s*", source)
    if not match:
        raise ValueError("O script público não contém o array CATALOG.")
    start = source.find("[", match.end())
    if start < 0:
        raise ValueError("O array CATALOG do site não foi encontrado.")
    end = _find_array_end(source, start)
    entries = json.loads(source[start:end + 1])
    if not isinstance(entries, list):
        raise ValueError("O catálogo público tem um formato inesperado.")

    items = []
    seen = set()
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        item = _without_comment_fields(raw)
        item_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not item_id or not title or item_id in seen:
            continue
        seen.add(item_id)
        items.append(item)
    if not items:
        raise ValueError("O catálogo público não contém projetos válidos.")
    return items


def _decode_config_value(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _catalog_overrides(config: dict) -> tuple[dict[str, dict], list[dict], set[str]]:
    """Lê exclusivamente o manifesto público e seus shards de catálogo."""
    manifest = _decode_config_value(config.get("pt_catalog_overrides_manifest"))
    if not isinstance(manifest, dict):
        raise ValueError("A configuração pública não informa as revisões do catálogo.")
    generation = str(manifest.get("generation") or "")
    shard_count = manifest.get("shardCount")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", generation):
        raise ValueError("A revisão pública do catálogo é inválida.")
    if not isinstance(shard_count, int) or not 0 <= shard_count <= MAX_OVERRIDE_SHARDS:
        raise ValueError("A quantidade de revisões públicas do catálogo é inválida.")

    edited: dict[str, dict] = {}
    added: list[dict] = []
    deleted: set[str] = set()
    prefix = f"pt_catalog_generation_{generation}_"
    for index in range(1, shard_count + 1):
        shard = _decode_config_value(config.get(f"{prefix}{index:03d}"))
        if not isinstance(shard, dict):
            continue
        shard_edits = shard.get("edited") or {}
        if isinstance(shard_edits, dict):
            for item_id, patch in shard_edits.items():
                if isinstance(patch, dict):
                    edited[str(item_id)] = _without_comment_fields(patch)
        shard_added = shard.get("added") or []
        if isinstance(shard_added, list):
            added.extend(_without_comment_fields(item) for item in shard_added if isinstance(item, dict))
        shard_deleted = shard.get("deleted") or []
        if isinstance(shard_deleted, list):
            deleted.update(str(item_id) for item_id in shard_deleted if item_id)
    return edited, added, deleted


def merge_public_overrides(items: list[dict], config: dict) -> list[dict]:
    edited, added, deleted = _catalog_overrides(config)
    merged = []
    seen = set()
    for raw in items:
        item_id = str(raw.get("id") or "")
        if not item_id or item_id in deleted:
            continue
        item = copy.deepcopy(raw)
        patch = edited.get(item_id)
        if patch:
            item.update(copy.deepcopy(patch))
        if not item.get("archived"):
            merged.append(_without_comment_fields(item))
            seen.add(item_id)
    for item in added:
        item_id = str(item.get("id") or "").strip()
        if item_id and item_id not in deleted and item_id not in seen and not item.get("archived"):
            merged.append(_without_comment_fields(copy.deepcopy(item)))
            seen.add(item_id)
    return merged


def _response_bytes(response, allowed_hosts: set[str]) -> bytes:
    try:
        response.raise_for_status()
        if (urlsplit(response.url).hostname or "").casefold() not in allowed_hosts:
            raise ValueError("O site redirecionou para um domínio não autorizado.")
        content = bytearray()
        for chunk in response.iter_content(64 * 1024):
            content.extend(chunk)
            if len(content) > MAX_CATALOG_BYTES:
                raise ValueError("A resposta pública excedeu o limite de tamanho.")
        return bytes(content)
    finally:
        response.close()


def _get_response(url: str, timeout: float):
    return requests.get(
        url,
        timeout=timeout,
        headers={
            "User-Agent": app_config.USER_AGENT,
            "Accept": "application/json, text/javascript, application/javascript, */*",
            "Cache-Control": "no-cache",
        },
        stream=True,
    )


def _public_config(timeout: float) -> tuple[dict, str]:
    last_error = None
    for url in (PUBLIC_CONFIG_URL, PUBLIC_CONFIG_SNAPSHOT_URL):
        host = urlsplit(url).hostname or ""
        try:
            response = _get_response(url, timeout)
            raw = _response_bytes(response, {host})
            content_type = response.headers.get("Content-Type", "").casefold()
            if "json" not in content_type:
                raise ValueError("A configuração pública não foi devolvida como JSON.")
            document = json.loads(raw.decode("utf-8-sig"))
            config = document.get("config") if isinstance(document, dict) else None
            if not isinstance(config, dict):
                raise ValueError("A configuração pública está em formato inesperado.")
            return config, ""
        except (requests.RequestException, ValueError, UnicodeError) as exc:
            last_error = exc
    return {}, f"Não foi possível atualizar as revisões públicas: {last_error}"


def _cache_path() -> Path:
    return paths.cache_dir() / "phantasie_catalog.json"


def _read_cache() -> PublicCatalog | None:
    try:
        saved = json.loads(_cache_path().read_text(encoding="utf-8"))
        if saved.get("schema") != _CACHE_SCHEMA or not isinstance(saved.get("items"), list):
            return None
        items = game_items(saved["items"])
        if not items:
            return None
        return PublicCatalog(items=items, source="cache", updated=str(saved.get("updated") or ""))
    except (OSError, ValueError, TypeError):
        return None


def load_cached_catalog() -> PublicCatalog | None:
    return _read_cache()


def load_public_catalog(timeout: float = 8.0) -> PublicCatalog:
    """Atualiza os dados públicos; em falha, devolve cache ou informa o erro."""
    try:
        separator = "&" if "?" in CATALOG_URL else "?"
        response = _get_response(f"{CATALOG_URL}{separator}v={int(time.time())}", timeout)
        raw = _response_bytes(response, {"www.phantasietranslate.com.br"})
        if "javascript" not in response.headers.get("Content-Type", "").casefold():
            raise ValueError("O catálogo público não foi devolvido como JavaScript.")
        source = raw.decode("utf-8-sig")
        items = parse_catalog_script(source)

        config, warning = _public_config(timeout)
        if config:
            try:
                items = merge_public_overrides(items, config)
            except ValueError as exc:
                warning = f"Não foi possível aplicar as revisões públicas: {exc}"
        items = game_items(items)
        if not items:
            raise ValueError("O catálogo público não contém jogos disponíveis.")

        updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cached = {"schema": _CACHE_SCHEMA, "updated": updated, "items": items}
        path = _cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
        return PublicCatalog(items=items, source="online", updated=updated, warning=warning)
    except (requests.RequestException, ValueError, UnicodeError, OSError) as exc:
        cached = _read_cache()
        if cached:
            cached.warning = f"Não foi possível atualizar o catálogo ({type(exc).__name__}: {exc})."
            return cached
        raise CatalogUnavailable(f"Catálogo online indisponível e sem cache local: {exc}") from exc


def safe_external_url(value: str) -> str:
    text = str(value or "").strip()
    try:
        parsed = urlsplit(text)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return text
    except ValueError:
        pass
    return ""


def safe_image_url(value: str) -> str:
    text = safe_external_url(value)
    if text and (urlsplit(text).hostname or "").casefold() in ALLOWED_IMAGE_HOSTS:
        return text
    return ""


def cache_public_image(url: str, timeout: float = 12.0) -> Path | None:
    """Armazena somente imagens HTTPS dos hosts oficiais de mídia/site."""
    safe_url = safe_image_url(url)
    if not safe_url:
        return None
    existing = installer_catalog.local_image(safe_url)
    if existing:
        return existing
    try:
        response = requests.get(
            safe_url, timeout=timeout, stream=True,
            headers={"User-Agent": app_config.USER_AGENT, "Accept": "image/*"},
        )
        with response:
            response.raise_for_status()
            if (urlsplit(response.url).hostname or "").casefold() not in ALLOWED_IMAGE_HOSTS:
                return None
            if not response.headers.get("Content-Type", "").casefold().startswith("image/"):
                return None
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data.extend(chunk)
                if len(data) > MAX_IMAGE_BYTES:
                    return None
        if not data:
            return None
        target = installer_catalog.image_cache_path(safe_url)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(bytes(data))
        temporary.replace(target)
        return target
    except (requests.RequestException, OSError, ValueError):
        return None


def official_item_url(item: dict) -> str:
    item_id = str(item.get("id") or "").strip()
    if not item_id:
        return ""
    from urllib.parse import quote

    return f"{SITE_BASE}/titulo/{quote(item_id, safe='')}"


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(char for char in folded if not unicodedata.combining(char))


def _nested_contents(item: dict) -> list[dict]:
    nested = []
    for key in ("collection", "volumes"):
        entries = item.get(key)
        if isinstance(entries, list):
            nested.extend(entry for entry in entries if isinstance(entry, dict))
    return nested


def _walk_contents(item: dict):
    yield item
    for entry in _nested_contents(item):
        yield from _walk_contents(entry)


def rating_for(item: dict) -> str:
    value = str(item.get("contentRating") or "").strip()
    if value:
        return value
    editions = list(_walk_contents(item))[1:]
    main = next((entry for entry in editions if entry.get("isMainCover")), None)
    ordered = ([main] if main else []) + [entry for entry in editions if entry is not main]
    return next((str(entry.get("contentRating") or "").strip() for entry in ordered if entry.get("contentRating")), "")


def _partner_name(value) -> str:
    name = str((value.get("name") or "") if isinstance(value, dict) else (value or "")).strip()
    normalized = _normalize(name).replace(" ", "")
    if normalized == "equipeparceira":
        return ""
    if normalized == "senbonzakura":
        return "Dispair Raid"
    if normalized == "retrojogos":
        return "Retro Jogos"
    return " ".join(name.split())


def responsible_names(item: dict) -> list[str]:
    names = []
    editions = list(_walk_contents(item))[1:]
    generic_parent = str(item.get("responsavel") or "").strip().casefold() == "equipe parceira"
    global_name = "" if item.get("partnerEnabled") is False else _partner_name(item.get("partnerTeam"))
    if global_name and (not editions or not generic_parent or item.get("partnerConfigured") is True):
        names.append(global_name)
    for edition in editions:
        if edition.get("partnerEnabled") is False:
            continue
        name = _partner_name(edition.get("partnerTeam"))
        if name and name not in names:
            names.append(name)
    return names or ["Phantasie Translate"]


def franchises_for(item: dict) -> list[str]:
    names = []
    for entry in _walk_contents(item):
        name = str(entry.get("franchise") or "").strip()
        if name and _normalize(name) not in {_normalize(existing) for existing in names}:
            names.append(name)
    return names


def _search_text(item: dict) -> str:
    terms = []
    for entry in _walk_contents(item):
        for key in ("title", "label", "name", "franchise"):
            text = str(entry.get(key) or "").strip()
            if text:
                terms.append(text)
        responsible = str(entry.get("responsavel") or "").strip()
        if responsible:
            terms.append(responsible)
    terms.extend((str(item.get("type") or ""), str(item.get("status") or ""), rating_for(item)))
    terms.extend(responsible_names(item))
    return _normalize(" ".join(terms))


def _origin_year(item: dict) -> int | None:
    years = []
    for entry in _walk_contents(item):
        match = re.search(r"(?:^|\D)((?:18|19|20|21)\d{2})(?:\D|$)", str(entry.get("year") or ""))
        if match:
            years.append(int(match.group(1)))
    return min(years) if years else None


def _date_timestamp(value) -> int | None:
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if not match:
        match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
        if not match:
            return None
        day, month, year = (int(part) for part in match.groups())
    else:
        year, month, day = (int(part) for part in match.groups())
    try:
        return datetime(year, month, day, tzinfo=timezone.utc).toordinal()
    except ValueError:
        return None


def _translation_date(item: dict) -> int | None:
    editions = list(_walk_contents(item))[1:]
    updates = [
        date for date in (_date_timestamp(entry.get("latestUpdateDate")) for entry in [item] + editions)
        if date is not None
    ]
    if updates:
        return max(updates)
    main_edition = next((entry for entry in editions if entry.get("isMainCover")), editions[0] if editions else {})
    releases = [main_edition.get("translationReleaseDate"), item.get("translationReleaseDate")]
    releases.extend(entry.get("translationReleaseDate") for entry in editions)
    return next((date for date in (_date_timestamp(value) for value in releases) if date is not None), None)


def _franchise_sort_key(item: dict) -> str:
    franchises = sorted(franchises_for(item), key=_normalize)
    edition_names = sorted(
        (
            str(entry.get("label") or entry.get("title") or entry.get("name") or "")
            for entry in list(_walk_contents(item))[1:]
            if entry.get("label") or entry.get("title") or entry.get("name")
        ),
        key=_normalize,
    )
    return " · ".join(franchises + (edition_names or [str(item.get("title") or "")]))


def filter_catalog(
    items: list[dict],
    query: str = "",
    item_type: str = "",
    franchise: str = "",
    rating: str = "",
    status: str = "",
    responsible: str = "",
    sort: str = "title-az",
) -> list[dict]:
    """Filtra o catálogo por facetas públicas e aplica uma ordenação estável."""
    q = _normalize(query.strip())
    filtered = []
    for item in game_items(items):
        if q and q not in _search_text(item):
            continue
        if item_type and str(item.get("type") or "") != item_type:
            continue
        if franchise and _normalize(franchise) not in {_normalize(name) for name in franchises_for(item)}:
            continue
        if rating and _normalize(rating_for(item)) != _normalize(rating):
            continue
        if status and str(item.get("status") or "") != status:
            continue
        if responsible and _normalize(responsible) not in {
            _normalize(name) for name in responsible_names(item)
        }:
            continue
        filtered.append(item)

    reverse = sort.endswith("-za") or sort.endswith("-desc")
    if sort.startswith("year-"):
        dated = [item for item in filtered if _origin_year(item) is not None]
        undated = [item for item in filtered if _origin_year(item) is None]
        dated.sort(key=lambda item: (_origin_year(item), _normalize(item.get("title", ""))), reverse=reverse)
        undated.sort(key=lambda item: _normalize(item.get("title", "")))
        filtered = dated + undated
    elif sort.startswith("translation-date-"):
        dated = [item for item in filtered if _translation_date(item) is not None]
        undated = [item for item in filtered if _translation_date(item) is None]
        dated.sort(key=lambda item: (_translation_date(item), _normalize(item.get("title", ""))), reverse=reverse)
        undated.sort(key=lambda item: _normalize(item.get("title", "")))
        filtered = dated + undated
    elif sort.startswith("franchise-"):
        filtered.sort(key=lambda item: (_normalize(_franchise_sort_key(item)), _normalize(item.get("title", ""))), reverse=reverse)
    else:
        filtered.sort(key=lambda item: (_normalize(item.get("title", "")), str(item.get("id") or "")), reverse=reverse)
    return filtered
