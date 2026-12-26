from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path
import requests

BASE_URL = "https://ftztnpjbbkmrycoqqqgk.supabase.co/rest/v1"

DEFAULT_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZ0enRucGpiYmttcnljb3FxcWdrIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzM2Mzg0NzYsImV4cCI6MjA4OTIxNDQ3Nn0."
    "smFrpcwiRdSKouFexrRrbOF834FLR2VqdnyxwVW8noE"
)

ANON_KEY = os.environ.get("STYGIAN_ANON_KEY", DEFAULT_ANON_KEY)

HEADERS = {
    "apikey": ANON_KEY,
    "Authorization": f"Bearer {ANON_KEY}",
    "Content-Type": "application/json",
    "Content-Profile": "public",
    "Accept-Profile": "public",
    "Origin": "https://www.stygian.moe",
    "Referer": "https://www.stygian.moe/",
    "User-Agent": "Mozilla/5.0",
}

SELECT_FIELDS = (
    "id,boss_id,version_id,difficulty,cost,limited_cost,time_seconds,"
    "link,link_type,is_verified,"
    "clear_characters("
        "character_id,constellation,weapon_id,weapon_refinement,imported_details,sort_order,"
        "characters(name,nickname,nicknames,file_path,rarity,limited,fortuna),"
        "weapons(name,nickname,file_path,rarity,limited,type)"
    "),"
    "clear_tag_assignments(clear_id,tag_id,clear_tags(id,label))"
)

BOSS_IDS = [
    "1f96a7e4-a173-48c5-ba10-e47362a60746",
    "6e691fe5-fe1b-44eb-aecd-cf76b87fe41c",
    "bb16d57b-4cdb-4e80-9384-690204130a73",
]

DATA_DIR = Path("data")
CUSTOM_CLEARS_PATH = DATA_DIR / "custom_clears.json"


def fetch_all_clear_ids(
    boss_id: str,
    difficulty: str = "Dire",
    page_size: int = 50,
    delay: float = 0.25,
) -> list[str]:
    rpc_url = f"{BASE_URL}/rpc/get_paginated_boss_clear_ids"
    all_ids: list[str] = []
    seen: set[str] = set()
    page = 1
    total_pages = None

    while True:
        payload = {
            "input_best_only": False,
            "input_boss_id": boss_id,
            "input_constellation": None,
            "input_difficulty": difficulty,
            "input_exclude_battle_pass_weapons": False,
            "input_exclude_character_constellation_ids": [],
            "input_exclude_character_constellation_values": [],
            "input_exclude_character_ids": [],
            "input_exclude_gacha_weapons": False,
            "input_green_only": False,
            "input_include_character_constellation_ids": [],
            "input_include_character_constellation_values": [],
            "input_include_character_ids": [],
            "input_include_mode": "and",
            "input_max_cost": None,
            "input_max_five_star_constellation": None,
            "input_max_time": None,
            "input_min_cost": None,
            "input_min_time": None,
            "input_only_limited_cost": False,
            "input_page": page,
            "input_page_size": page_size,
            "input_sort_direction": "asc",
            "input_sort_key": "cost",
            "input_version_id": None,
        }

        resp = requests.post(rpc_url, headers=HEADERS, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        clear_ids = data.get("clear_ids") or []
        total_count = data.get("total_count")

        if total_pages is None and isinstance(total_count, int) and total_count > 0:
            total_pages = math.ceil(total_count / page_size)
            print(f"\nBoss {boss_id} ({difficulty}) : {total_count} clears -> ~{total_pages} pages (taille {page_size})")

        if not clear_ids:
            break

        new_count = 0
        for cid in clear_ids:
            if cid not in seen:
                seen.add(cid)
                all_ids.append(cid)
                new_count += 1

        print(f"  Page {page}{f'/{total_pages}' if total_pages else ''} : +{new_count} IDs (cumul : {len(all_ids)})")

        if new_count == 0 or (total_pages is not None and page >= total_pages):
            break

        page += 1
        time.sleep(delay)

    return all_ids


def fetch_clears_by_ids(
    clear_ids: list[str],
    batch_size: int = 50,
    delay: float = 0.25,
) -> list[dict]:
    clears_url = f"{BASE_URL}/clears"
    results: list[dict] = []

    for i in range(0, len(clear_ids), batch_size):
        batch = clear_ids[i : i + batch_size]
        in_filter = f"({','.join(batch)})"
        params = {
            "select": SELECT_FIELDS,
            "id": f"in.{in_filter}",
        }
        resp = requests.get(clears_url, headers=HEADERS, params=params, timeout=30)
        resp.raise_for_status()
        batch_data = resp.json()
        results.extend(batch_data)
        print(f"  Détails récupérés : {len(results)}/{len(clear_ids)}")
        time.sleep(delay)

    order_map = {cid: idx for idx, cid in enumerate(clear_ids)}
    results.sort(key=lambda item: order_map.get(item.get("id"), len(order_map)))
    return results


def simplify_clear(raw: dict) -> dict:
    members = sorted(raw.get("clear_characters") or [], key=lambda m: m.get("sort_order", 0))
    team = []
    for m in members:
        char_obj = m.get("characters") or {}
        weap_obj = m.get("weapons") or {}
        team.append({
            "character_id": m.get("character_id"),
            "character": char_obj.get("name"),
            "rarity": char_obj.get("rarity"),
            "limited": char_obj.get("limited"),
            "constellation": m.get("constellation", 0),
            "weapon_id": m.get("weapon_id"),
            "weapon": weap_obj.get("name"),
            "weapon_rarity": weap_obj.get("rarity"),
            "weapon_limited": weap_obj.get("limited"),
            "refinement": m.get("weapon_refinement", 1),
        })

    tags = [
        (t.get("clear_tags") or {}).get("label")
        for t in (raw.get("clear_tag_assignments") or [])
        if (t.get("clear_tags") or {}).get("label")
    ]

    return {
        "id": raw.get("id"),
        "boss_id": raw.get("boss_id"),
        "version_id": raw.get("version_id"),
        "difficulty": raw.get("difficulty"),
        "cost": raw.get("cost"),
        "limited_cost": raw.get("limited_cost"),
        "time_seconds": raw.get("time_seconds"),
        "is_verified": raw.get("is_verified"),
        "link": raw.get("link"),
        "tags": tags,
        "team": team,
    }


def load_json_dict(path: Path) -> dict[str, list[dict]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Attention : impossible de lire {path} ({exc})")
        return {}
    if not isinstance(data, dict):
        return {}
    normalized: dict[str, list[dict]] = {}
    for boss_id, clears in data.items():
        if isinstance(clears, list):
            normalized[str(boss_id)] = clears
    return normalized


def merge_clears_by_boss(
    remote_by_boss: dict[str, list[dict]],
    custom_by_boss: dict[str, list[dict]],
    fallback_by_boss: dict[str, list[dict]] | None = None,
) -> dict[str, list[dict]]:
    fallback_by_boss = fallback_by_boss or {}
    all_boss_ids = list(
        dict.fromkeys([
            *remote_by_boss.keys(),
            *custom_by_boss.keys(),
            *fallback_by_boss.keys(),
        ])
    )

    merged: dict[str, list[dict]] = {}
    for boss_id in all_boss_ids:
        custom_list = custom_by_boss.get(boss_id) or []
        remote_list = remote_by_boss.get(boss_id) or []
        if not remote_list and fallback_by_boss.get(boss_id):
            remote_list = fallback_by_boss[boss_id]

        seen_ids: set[str] = set()
        combined: list[dict] = []

        # Priorité aux clears personnalisés en cas de doublon d'id
        for item in [*custom_list, *remote_list]:
            if not isinstance(item, dict):
                continue
            cid = item.get("id")
            if cid:
                cid_str = str(cid)
                if cid_str in seen_ids:
                    continue
                seen_ids.add(cid_str)
            combined.append(item)

        merged[boss_id] = combined

    return merged


def main() -> None:
    difficulty = "Dire"
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    all_path = DATA_DIR / f"stygian_all_bosses_{difficulty}_clean.json"
    previous_by_boss = load_json_dict(all_path)
    custom_by_boss = load_json_dict(CUSTOM_CLEARS_PATH)

    remote_clean_by_boss: dict[str, list[dict]] = {}
    all_boss_ids = list(dict.fromkeys([*BOSS_IDS, *custom_by_boss.keys()]))

    for boss_id in all_boss_ids:
        try:
            clear_ids = fetch_all_clear_ids(boss_id=boss_id, difficulty=difficulty, page_size=50)
            raw_clears = fetch_clears_by_ids(clear_ids=clear_ids, batch_size=50)
            clean_clears = [simplify_clear(c) for c in raw_clears]
            remote_clean_by_boss[boss_id] = clean_clears
            print(f"Boss {boss_id} récupéré : {len(clean_clears)} clears distants.")
        except Exception as exc:
            print(f"Erreur fetch pour le boss {boss_id} : {exc}")
            if boss_id in previous_by_boss:
                remote_clean_by_boss[boss_id] = previous_by_boss[boss_id]
                print(f"  -> Repli sur l'ancien cache ({len(previous_by_boss[boss_id])} clears).")
            else:
                remote_clean_by_boss[boss_id] = []

    merged_by_boss = merge_clears_by_boss(
        remote_by_boss=remote_clean_by_boss,
        custom_by_boss=custom_by_boss,
        fallback_by_boss=previous_by_boss,
    )

    all_path.write_text(
        json.dumps(merged_by_boss, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    total_custom = sum(len(v) for v in custom_by_boss.values())
    total_merged = sum(len(v) for v in merged_by_boss.values())
    print(
        f"\nExtraction + merge terminés : {total_merged} clears au total "
        f"(dont {total_custom} custom) écrits dans {all_path}."
    )


if __name__ == "__main__":
    main()