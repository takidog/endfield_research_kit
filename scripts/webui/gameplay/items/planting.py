"""Exact planting/building/reward joins for item provenance, not crafting.

PlantingDataTable's authored reward IDs select RewardSoilTable rows. Building
items join only through FactoryBuildingItemTable.buildingId. Fixed bundles,
alternate rewards and enabled mutation rewards stay separate; neither planting
parameter units nor reward-branch selection are inferred. A soil item is a
source facility, not an ingredient consumed once per harvest.
"""
from __future__ import annotations

from collections import defaultdict


def build_planting_links(tables, item_ref, localize, source):
    buildings = tables.get("FactoryBuildingTable", {})
    soils = defaultdict(list)
    for key, row in sorted(tables.get("FactoryBuildingItemTable", {}).items()):
        soils[str(row.get("buildingId", ""))].append((key, row))
    links, unresolved = [], []
    for planting_id, planting in sorted(tables.get("PlantingDataTable", {}).items()):
        variants = defaultdict(list)
        for field in ("rewardId", "newRewardId", "mutationRewardId"):
            reward_id = planting.get(field)
            if not reward_id or (field == "mutationRewardId" and not planting.get("enableMutation")):
                continue
            # Mutation is always a separate conditional route, even if its reward
            # happens to have the same ID as a normal route.
            variants[(str(reward_id), field == "mutationRewardId")].append(field)
        for (reward_id, mutation), fields in variants.items():
            reward = tables.get("RewardSoilTable", {}).get(reward_id)
            if reward is None:
                unresolved.append({"table": "PlantingDataTable", "row": planting_id,
                                   "field": ", ".join(fields), "target": reward_id})
                continue
            outputs = []
            for bundle in reward.get("itemBundles", []):
                count = bundle.get("count")
                if isinstance(count, (int, float)) and not isinstance(count, bool) and count > 0:
                    ref = item_ref(bundle.get("id"), count)
                    outputs.append(ref)
                    if not ref["resolved"]:
                        unresolved.append({"table": "RewardSoilTable", "row": reward_id,
                                           "field": "itemBundles", "target": ref["id"]})
            soil_items = [item_ref(row.get("itemId")) for _, row in soils[planting_id]]
            sources = [source("PlantingDataTable", planting_id, ", ".join(fields + ["plantingSteps", "enableMutation"])),
                       source("RewardSoilTable", reward_id, "itemBundles, probItemBundles")]
            sources.extend(source("FactoryBuildingItemTable", key, "itemId, buildingId")
                           for key, _ in soils[planting_id])
            building = buildings.get(planting_id, {})
            if building:
                sources.append(source("FactoryBuildingTable", planting_id, "name, placeLevels, placeDomains"))
            hints = []
            soil_ids = {ref["id"] for ref in soil_items}
            output_ids = {ref["id"] for ref in outputs}
            for key, row in sorted(tables.get("CropObtainWayTable", {}).items()):
                if row.get("soilItemId") in soil_ids and row.get("itemId") in output_ids:
                    hints.append({"soil": item_ref(row["soilItemId"], row.get("soilItemNum")),
                                  "crop": item_ref(row["itemId"], row.get("itemNum")),
                                  "text": localize(row.get("textId")), "questId": row.get("questId"),
                                  "phaseId": row.get("phaseId"), "phaseArgs": row.get("phaseArgs")})
                    sources.append(source("CropObtainWayTable", key,
                                          "soilItemId, soilItemNum, itemId, itemNum, questId"))
            steps = []
            for step in planting.get("plantingSteps", []):
                step_id = str(step.get("plantingStepType", ""))
                labels = tables.get("PlantingStepConstTable", {}).get(step_id, {})
                if labels:
                    sources.append(source("PlantingStepConstTable", step_id, "btnText, stepDescription"))
                steps.append({"type": step_id, "title": localize(labels.get("btnText")) or step_id,
                              "description": localize(labels.get("stepDescription")),
                              "parameters": step.get("plantingStepParameter", {})})
            links.append({
                "id": f"planting:{planting_id}:{'mutation' if mutation else 'harvest'}:{reward_id}",
                "plantingId": planting_id,
                "title": localize(building.get("name")) or localize(planting.get("name")) or planting_id,
                "soilItems": soil_items, "outputs": outputs, "rewardId": reward_id,
                "rewardFields": fields, "mutation": mutation,
                "hasRandomRewards": bool(reward.get("probItemBundles")),
                "randomRewards": reward.get("probItemBundles", []),
                "obtainHints": hints, "steps": steps,
                "configuration": {"fertilizeCount": planting.get("fertilizeCount"),
                                  "enableMutation": planting.get("enableMutation"),
                                  "placeLevels": building.get("placeLevels", []),
                                  "placeDomains": building.get("placeDomains", [])},
                "sources": sources,
            })
    return links, unresolved
