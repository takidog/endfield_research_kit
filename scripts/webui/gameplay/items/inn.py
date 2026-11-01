"""Inn dish recipes with exact ingredient, dish, recipe-item and topic joins.

InnUtils.getDishCraftInfo pairs ingredient/ingredientNum and publishes one dish
as its outcome. getDishCookTotalMs multiplies timeCost by 1000; kitchen and rush
modifiers belong to getDishRealCookSeconds and are not applied here. Missing
configured quantities remain unknown rather than inheriting UI fallbacks.
"""
from __future__ import annotations

import math


def build_inn_dishes(tables, item_ref, localize, source):
    dishes, unresolved = [], []
    categories = tables.get("InnDishCategoryTable", {})
    topics = tables.get("InnTopicTable", {})
    for key, row in sorted(tables.get("InnDishTable", {}).items()):
        sources = [source("InnDishTable", key,
                          "id, ingredient, ingredientNum, recipeId, category, timeCost, unlockLevel, unlockTopicId, unlockTopicStarNum")]

        def ref(item_id, field, count=None):
            result = item_ref(item_id, count)
            if not result["resolved"]:
                unresolved.append({"table": "InnDishTable", "row": key, "field": field, "target": result["id"]})
            return result

        ingredients = []
        ids, counts = row.get("ingredient", []), row.get("ingredientNum", [])
        for index, item_id in enumerate(ids):
            if not item_id:
                continue
            count = counts[index] if index < len(counts) else None
            known = (isinstance(count, (int, float)) and not isinstance(count, bool)
                     and math.isfinite(count) and count > 0)
            ingredient = ref(item_id, f"ingredient[{index}]", count if known else None)
            if not known:
                ingredient["quantityDataUnavailable"] = True
                unresolved.append({"table": "InnDishTable", "row": key,
                                   "field": f"ingredientNum[{index}]", "target": str(item_id)})
            ingredients.append(ingredient)
        if len(counts) > len(ids):
            unresolved.append({"table": "InnDishTable", "row": key,
                               "field": "ingredientNum", "target": "unpaired ingredient quantities"})
        category_id = str(row.get("category") or "")
        category = categories.get(category_id, {})
        if category:
            sources.append(source("InnDishCategoryTable", category_id, "name"))
        elif category_id:
            unresolved.append({"table": "InnDishTable", "row": key,
                               "field": "category", "target": category_id})
        topic_id = str(row.get("unlockTopicId") or "")
        topic = topics.get(topic_id, {})
        if topic:
            sources.append(source("InnTopicTable", topic_id, "name"))
        elif topic_id:
            unresolved.append({"table": "InnDishTable", "row": key,
                               "field": "unlockTopicId", "target": topic_id})
        seconds = row.get("timeCost")
        known_time = (isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
                      and math.isfinite(seconds) and seconds > 0)
        dishes.append({
            "id": key, "dish": ref(row.get("id") or key, "id", 1),
            "ingredients": ingredients,
            "recipeItem": ref(row["recipeId"], "recipeId") if row.get("recipeId") else None,
            "category": {"id": category_id, "title": localize(category.get("name")) or category_id},
            "baseDurationSeconds": seconds if known_time else None,
            "unlock": {"level": row.get("unlockLevel"), "topicId": topic_id,
                       "topicTitle": localize(topic.get("name")) or topic_id,
                       "topicStars": row.get("unlockTopicStarNum")},
            "configuration": {"timeCost": seconds, "ingredientNum": counts},
            "sources": sources,
        })
    return dishes, unresolved
