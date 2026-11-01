"""Project warehouse packing eligibility and per-item capacity from tables.

DomainDepotGoodsPackCtrl filters FactoryItemTable.deliverItemTypeList, reads
value, and sums value * selected count. Type labels and damage descriptions
come from DomainDepotDeliverItemTypeTable; UI fragility badges and a player's
unlocked depot types are not inferred here.
"""
from __future__ import annotations

import math


def build_depot_packing(tables, item_ref, localize, source):
    packing, unresolved = {}, []
    types = tables.get("DomainDepotDeliverItemTypeTable", {})
    for item_id, factory in sorted(tables.get("FactoryItemTable", {}).items()):
        type_ids = list(dict.fromkeys(str(value) for value in factory.get("deliverItemTypeList", [])))
        if not type_ids or item_id not in tables.get("ItemTable", {}):
            continue
        sources = [source("FactoryItemTable", item_id, "deliverItemTypeList, value")]
        categories = []
        for type_id in type_ids:
            row = types.get(type_id)
            if row is None:
                unresolved.append({"table": "FactoryItemTable", "row": item_id,
                                   "field": "deliverItemTypeList", "target": type_id})
            else:
                sources.append(source("DomainDepotDeliverItemTypeTable", type_id, "typeDesc, fragileDesc"))
            categories.append({
                "id": type_id, "resolved": row is not None,
                "title": localize((row or {}).get("typeDesc")) or type_id,
                "damageDescription": localize((row or {}).get("fragileDesc")),
            })
        value = factory.get("value")
        valid_value = (isinstance(value, (int, float)) and not isinstance(value, bool)
                       and math.isfinite(value) and value >= 0)
        packing[item_id] = [{
            "item": item_ref(item_id), "capacityPerItem": value if valid_value else None,
            "configuredValue": value, "categories": categories, "sources": sources,
        }]
    return packing, unresolved
