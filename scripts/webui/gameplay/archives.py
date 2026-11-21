"""Publish PRTS archive groups and exact localized text joins for Gameplay.

Run through ``python -m scripts.webui.gameplay.build_gameplay --stage archives``.
Only table data is required; no Story, media export or native claims are used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from scripts.common import write_json
from scripts.repo_paths import REPO_ROOT
from scripts.source_paths import ExportLayout

SCHEMA = "endfield.gameplay-archives.v1"
TABLE_NAMES = ("PrtsAllItem", "PrtsFirstLv", "PrtsCategory", "PrtsPage", "RichContentTable", "RadioTable")
BOUNDARY = (
    "Exact PRTS group, entry, category, page and contentId joins. Localized text is "
    "quoted from the selected language table. Archive statements prove the authored "
    "document's wording, not independent historical truth, acquisition locations, "
    "unlock conditions or player state. Radio text is a transcript, not audio evidence; "
    "inline media and images are not visually verified. Missing joins remain explicit."
)


def source(table, row, field=""):
    return {"table": table, "row": str(row), "field": field}


def build_catalog(tables: dict, texts: dict, language: str) -> dict:
    """Keep 64-bit localization keys in Python and publish them as strings."""
    records = {}
    all_items = tables["PrtsAllItem"]
    first_levels = tables["PrtsFirstLv"]
    # The stored forward/back links are checked, never inferred from a title.
    groups = {key: dict(row) for key, row in first_levels.items()}
    for key, item in all_items.items():
        group_id = str(item.get("firstLvId") or key)
        if group_id not in groups:
            groups[group_id] = {"name": item.get("name"), "itemIds": [], "missingGroup": True}
    for group_id, group in sorted(groups.items()):
        gaps = []

        def localized(value, table, key, field):
            refs = [source(table, key, field)]
            if not isinstance(value, dict):
                return str(value or ""), refs
            text_id = str(value.get("id", 0))
            if text_id != "0":
                refs.append(source("I18nTextTable_" + language, text_id))
                translated = texts.get(text_id)
                if isinstance(translated, dict):
                    translated = translated.get("text")
                if isinstance(translated, str) and translated:
                    return translated, refs
                gaps.append(f"Missing {language} text: {table}.{key}.{field} ({text_id})")
            return str(value.get("text") or ""), refs

        title, title_sources = localized(group.get("name"), "PrtsFirstLv", group_id, "name")
        category_id = str(group.get("categoryId") or "")
        category_row = tables["PrtsCategory"].get(category_id, {})
        category, category_sources = localized(category_row.get("name"), "PrtsCategory", category_id, "name")
        category_sources.insert(0, source("PrtsFirstLv", group_id, "categoryId"))
        if not category_row:
            gaps.append("Missing category: " + (category_id or group_id))
        stored_ids = list(dict.fromkeys(str(x) for x in group.get("itemIds", [])))
        member_ids = [key for key, item in all_items.items() if str(item.get("firstLvId") or key) == group_id]
        if group.get("missingGroup"):
            gaps.append("Missing PrtsFirstLv: " + group_id)
            title_sources = []
        for key in stored_ids:
            if key not in member_ids:
                gaps.append("Unresolved or inconsistent group member: " + key)
        entries, pages = [], {}
        for item_id in sorted(member_ids, key=lambda key: (all_items[key].get("order", 0), key)):
            item = all_items[item_id]
            if item_id not in stored_ids and not group.get("missingGroup"):
                gaps.append("Entry is absent from group.itemIds: " + item_id)
            entry_title, entry_sources = localized(item.get("name"), "PrtsAllItem", item_id, "name")
            description, description_sources = localized(item.get("desc"), "PrtsAllItem", item_id, "desc")
            page_id = str(item.get("type") or "")
            page_row = tables["PrtsPage"].get(page_id, {})
            page_title, page_sources = localized(page_row.get("name"), "PrtsPage", page_id, "name")
            page_sources.insert(0, source("PrtsAllItem", item_id, "type"))
            if page_row:
                pages[page_id] = {"id": page_id, "title": page_title, "sources": page_sources}
            else:
                gaps.append("Missing PrtsPage: " + page_id)
            content_id = str(item.get("contentId") or "")
            link_sources = [source("PrtsAllItem", item_id, "contentId")]
            paragraphs, content_title, content_title_sources = [], "", []
            rich = tables["RichContentTable"].get(content_id)
            radio = tables["RadioTable"].get(content_id)
            content_kind = "missing"
            if isinstance(rich, dict):
                content_kind = "text"
                content_title, content_title_sources = localized(rich.get("title"), "RichContentTable", content_id, "title")
                for index, part in enumerate(rich.get("contentList", [])):
                    text, refs = localized(part.get("content"), "RichContentTable", content_id, f"contentList[{index}].content")
                    paragraphs.append({"order": index + 1, "text": text, "sources": link_sources + refs})
            elif isinstance(radio, dict):
                content_kind = "radio_transcript"
                # Retain serialized order and stored index, without claiming playback timing.
                for index, part in enumerate(radio.get("radioSingleDataList", [])):
                    prefix = f"radioSingleDataList[{index}]"
                    text, refs = localized(part.get("radioText"), "RadioTable", content_id, prefix + ".radioText")
                    speaker, speaker_refs = localized(part.get("actorName"), "RadioTable", content_id, prefix + ".actorName")
                    paragraphs.append({"order": index + 1, "storedIndex": part.get("index"), "text": text,
                                       "speaker": speaker, "sources": link_sources + refs + speaker_refs})
            else:
                gaps.append("No supported text payload for " + item_id + ": " + content_id)
            entries.append({"id": item_id, "title": entry_title, "sources": entry_sources,
                            "description": description, "descriptionSources": description_sources,
                            "contentId": content_id, "contentKind": content_kind,
                            "contentTitle": content_title, "contentTitleSources": link_sources + content_title_sources,
                            "paragraphs": paragraphs})
        if not entries:
            gaps.append("No linked archive entries: " + group_id)
        records[group_id] = {"id": group_id, "kind": "archives", "title": title or group_id,
                             "titleSources": title_sources, "category": {"id": category_id, "title": category, "sources": category_sources},
                             "pages": list(pages.values()), "entries": entries, "gaps": list(dict.fromkeys(gaps)),
                             "sources": [source("PrtsFirstLv", group_id, "itemIds")] if not group.get("missingGroup") else []}
    return {"records": records, "stats": {"archives": len(records), "entries": sum(len(r["entries"]) for r in records.values()),
            "paragraphs": sum(len(e["paragraphs"]) for r in records.values() for e in r["entries"]),
            "categories": dict(Counter(r["category"]["title"] or "unresolved" for r in records.values())),
            "withGaps": sum(bool(r["gaps"]) for r in records.values())}}


def read_table(path: Path):
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Archive table must be an object: {path}")
    return data, {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(data)}


def publish(catalog, language, out_dir, inputs):
    index = {"schema": SCHEMA, "language": language, "generatedAt": datetime.now(timezone.utc).isoformat(),
             "evidenceBoundary": BOUNDARY, "inputs": inputs, "stats": catalog["stats"], "archives": []}
    shards = defaultdict(dict)
    for key, row in catalog["records"].items():
        detail = "archives/" + hashlib.sha256(key.encode()).hexdigest()[0] + ".json"
        shards[detail][key] = row
        aliases = sorted({v for e in row["entries"] for v in [e["id"], e["title"], e["contentId"], e["contentTitle"]]} - {""})
        index["archives"].append({"id": key, "kind": "archives", "title": row["title"], "aliases": aliases,
                                  "category": row["category"]["title"], "pages": [p["title"] for p in row["pages"]],
                                  "detail": detail, "entryCount": len(row["entries"]), "gapCount": len(row["gaps"]),
                                  "searchText": "\n".join(e["description"] + "\n" + "\n".join(p["text"] for p in e["paragraphs"]) for e in row["entries"])})
    for detail, records in shards.items():
        write_json(out_dir / detail, {"schema": SCHEMA, "language": language, "records": records})
    write_json(out_dir / "index.json", index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-root", type=Path, default=ExportLayout.configured().root)
    parser.add_argument("--table-root", type=Path, help="Focused decoded Table directory (no full export required).")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "webui/data")
    parser.add_argument("--languages", nargs="+", default=["CN"])
    parser.add_argument("--default-language", default="CN")
    args = parser.parse_args(argv)
    languages = list(dict.fromkeys(x.upper() for x in args.languages))
    default = args.default_language.upper()
    if default not in languages or any(not x.isascii() or not x.isalpha() or len(x) > 8 for x in languages):
        parser.error("Use ASCII language codes and include the default language in --languages")
    table_root = args.table_root or ExportLayout(args.export_root).table_dir
    tables, inputs = {}, []
    for name in TABLE_NAMES:
        tables[name], receipt = read_table(table_root / (name + ".json"))
        inputs.append(receipt)
    localized = {lang: read_table(table_root / ("I18nTextTable_" + lang + ".json")) for lang in languages}
    for lang, (texts, receipt) in localized.items():
        catalog = build_catalog(tables, texts, lang)
        publish(catalog, lang, args.out_dir / "lang" / lang / "gameplay/archives", inputs + [receipt])
        print(lang + ": " + json.dumps(catalog["stats"], ensure_ascii=False))
    write_json(args.out_dir / "gameplay/archives/manifest.json", {"schema": SCHEMA, "languages": languages, "defaultLanguage": default})
    return 0
