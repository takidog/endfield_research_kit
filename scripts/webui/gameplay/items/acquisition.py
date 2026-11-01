"""Project authored item obtain hints and their exact shop navigation targets.

ItemTable.obtainWayIds joins SystemJumpTable; localized desc is the game's
own acquisition hint, not a reconstructed drop table. Shop phase arguments
name a shop group and optional initially selected tab. ShopCtrl.OnCreate and
InitShopTabs consume them that way; a same-group listing is distinguished
from an exact-tab listing. No merchant is inferred from a similar name.

Map resourceItemId can differ from the originating item because multiple
items share a navigation hint. Preserve it verbatim, never turn it into a
box-content, position, probability, or live availability claim. Missing and
malformed references retain the hint while withholding the shop join.
"""
from __future__ import annotations

import json
from typing import Any, Callable


def build_obtain_ways(tables: dict[str, dict[str, Any]], localize: Callable[[Any], str]
                      ) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, str]]]:
    jumps = tables.get("SystemJumpTable", {})
    shops = tables.get("ShopTable", {})
    groups = tables.get("ShopGroupTable", {})
    result: dict[str, list[dict[str, Any]]] = {}
    unresolved: list[dict[str, str]] = []

    def source(table: str, key: str, field: str) -> dict[str, str]:
        return {"table": table, "row": str(key), "field": field}

    def missing(table: str, key: str, field: str, target: str) -> None:
        unresolved.append({**source(table, key, field), "target": target})

    for item_id, item in tables.get("ItemTable", {}).items():
        ways = []
        for jump_id in dict.fromkeys(item.get("obtainWayIds", [])):
            origin = source("ItemTable", item_id, "obtainWayIds")
            jump = jumps.get(jump_id)
            if not isinstance(jump, dict):
                missing("ItemTable", item_id, "obtainWayIds", jump_id)
                ways.append({"id": jump_id, "sourceItemId": item_id, "title": jump_id,
                             "resolved": False, "sources": [origin]})
                continue
            sources = [origin, source("SystemJumpTable", jump_id, "desc, phaseId, phaseArgs, autoUseItemArg, preJumpId")]
            raw_args = jump.get("phaseArgs", "")
            try:
                args = (json.loads(raw_args) if raw_args.strip() else {}) if isinstance(raw_args, str) else raw_args
                if not isinstance(args, dict):
                    raise ValueError("phaseArgs must be an object")
            except (ValueError, TypeError):
                args = None
                missing("SystemJumpTable", jump_id, "phaseArgs", "invalid_json_object")
            way = {"id": jump_id, "sourceItemId": item_id,
                   "title": localize(jump.get("desc")) or jump_id, "resolved": True,
                   "phaseId": jump.get("phaseId", ""), "phaseArgs": args,
                   "autoUseItemArg": bool(jump.get("autoUseItemArg")),
                   "preJumpId": jump.get("preJumpId", ""), "sources": sources}
            if args is None:
                way["rawPhaseArgs"] = raw_args
            if way["phaseId"] == "Shop" and args is not None:
                shop_id = args.get("shopId", "")
                group_id = args.get("shopGroupId", "")
                if not isinstance(shop_id, str) or not isinstance(group_id, str):
                    missing("SystemJumpTable", jump_id, "phaseArgs", "invalid_shop_identifier")
                    way["shop"] = {"id": "", "title": "", "groupId": "", "groupTitle": "", "resolved": False}
                    ways.append(way)
                    continue
                shop = shops.get(shop_id, {})
                group = groups.get(group_id, {})
                valid = bool(group) and (not shop_id or bool(shop))
                if not group:
                    missing("SystemJumpTable", jump_id, "phaseArgs.shopGroupId", str(group_id))
                else:
                    sources.append(source("ShopGroupTable", group_id, "shopGroupName, shopIds"))
                if shop_id:
                    if not shop:
                        missing("SystemJumpTable", jump_id, "phaseArgs.shopId", str(shop_id))
                    else:
                        sources.append(source("ShopTable", shop_id, "shopName, shopGroupId"))
                        valid = valid and shop.get("shopGroupId") == group_id and shop_id in group.get("shopIds", [])
                        if not valid:
                            missing("SystemJumpTable", jump_id, "phaseArgs", "inconsistent_shop_group")
                way["shop"] = {"id": shop_id, "title": localize(shop.get("shopName")) or shop_id,
                               "groupId": group_id, "groupTitle": localize(group.get("shopGroupName")) or group_id,
                               "resolved": valid}
            ways.append(way)
        result[item_id] = ways
    return result, unresolved


def obtain_ways_for_shop(ways: list[dict[str, Any]], shop_id: str, group_id: str,
                         groups: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Bind only the originating item's hints to its actual reward listing."""
    result = []
    for way in ways:
        shop = way.get("shop", {})
        if not shop.get("resolved") or shop.get("groupId") != group_id:
            continue
        if shop.get("id") == shop_id:
            result.append({**way, "shopMatch": "shop"})
        elif shop_id in groups.get(group_id, {}).get("shopIds", []):
            result.append({**way, "shopMatch": "shopGroup"})
    return result
