#!/usr/bin/env python3
"""KROK 103: Deterministic content generator for expanding dungeon rooms and expedition scenes.

This script expands content JSONs without manual editing:
- dungeon_rooms_v1.json: 9 → 27 rooms (already done, but script can generate more)
- expedition_scenes_v1.json: 30 → 90 scenes (already done, but script can generate more)

Determinism: Uses SHA-256 hashing from stable strings (no randomness).
"""

import json
import hashlib
from pathlib import Path
from typing import Any, Dict, List


def _sha256_hex(s: str) -> str:
    """Deterministic hash from string."""
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _stable_mod(text: str, mod: int) -> int:
    """Deterministic modulo from text."""
    if mod <= 0:
        raise ValueError("mod must be positive")
    h = hashlib.sha256(text.encode("utf-8")).digest()
    n = int.from_bytes(h[:8], "big", signed=False)
    return n % mod


def expand_dungeon_rooms(repo_root: Path, target_count: int = 27) -> None:
    """Expand dungeon_rooms_v1.json to target_count rooms (3 archetypes × N rooms)."""
    rooms_file = repo_root / "game" / "content" / "dungeon_rooms_v1.json"
    
    if not rooms_file.exists():
        print(f"ERROR: {rooms_file} not found")
        return
    
    with open(rooms_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    rooms = data.get("rooms", {})
    current_count = len(rooms)
    
    if current_count >= target_count:
        print(f"INFO: Already has {current_count} rooms (target: {target_count})")
        return
    
    archetypes = ["ruins", "cave", "tower"]
    enemy_types = {"ruins": "undead", "cave": "beasts", "tower": "cultists"}
    rooms_per_archetype = target_count // 3
    
    # Generate new rooms deterministically
    for archetype in archetypes:
        for room_num in range(1, rooms_per_archetype + 1):
            room_id = f"{archetype}_r{room_num:02d}"
            if room_id in rooms:
                continue  # Skip existing
            
            # Deterministic flavor text variants
            seed = f"room_seed_v1|{archetype}|{room_num}"
            variant = _stable_mod(seed, 5)
            
            difficulty = "low" if room_num <= 3 else ("medium" if room_num <= 6 else "boss")
            pressure_choice = (room_num >= 4 and room_num <= 6)
            
            flavor_templates = {
                "ruins": [
                    "Ancient stone crumbles under your feet. Shadows move in the corners.",
                    "Broken pillars line the hall. Dust falls from the ceiling.",
                    "A collapsed passage. You must squeeze through carefully.",
                    "The corridor narrows. You hear whispers from the walls.",
                    "A trap-filled chamber. Pressure plates cover the floor.",
                ],
                "cave": [
                    "Damp air fills your lungs. Something growls in the darkness.",
                    "Stalactites drip from above. The path is slippery.",
                    "A narrow tunnel. You must crawl on hands and knees.",
                    "The path splits. You choose the deeper tunnel.",
                    "A pack of wolves blocks the way. Their eyes gleam in the dark.",
                ],
                "tower": [
                    "Stairs wind upward. Strange symbols glow on the walls.",
                    "A library of forbidden tomes. The air smells of incense.",
                    "A narrow spiral staircase. Each step creaks ominously.",
                    "A ritual chamber. The cultists chant in unison.",
                    "A summoning circle glows. Dark energy swirls within.",
                ],
            }
            
            flavor_list = flavor_templates.get(archetype, flavor_templates["ruins"])
            flavor_text = flavor_list[variant % len(flavor_list)]
            
            # Boss rooms get special flavor
            if difficulty == "boss":
                boss_flavors = {
                    "ruins": "The final crypt. Ancient curses echo through the chamber.",
                    "cave": "The deepest chamber. Ancient beasts guard their lair.",
                    "tower": "The apex of the tower. The cult's ultimate power awaits.",
                }
                flavor_text = boss_flavors.get(archetype, flavor_text)
            
            room = {
                "id": room_id,
                "archetype": archetype,
                "room_number": room_num,
                "flavor_text": flavor_text,
                "enemy_type": enemy_types[archetype],
                "difficulty": difficulty,
            }
            
            if pressure_choice:
                room["pressure_choice"] = True
            
            rooms[room_id] = room
    
    data["rooms"] = rooms
    
    # Write back (canonical JSON)
    with open(rooms_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=False)
    
    print(f"SUCCESS: Expanded to {len(rooms)} rooms")


def expand_expedition_scenes(repo_root: Path, target_count: int = 90) -> None:
    """Expand expedition_scenes_v1.json to target_count scenes."""
    scenes_file = repo_root / "game" / "content" / "expedition_scenes_v1.json"
    
    if not scenes_file.exists():
        print(f"ERROR: {scenes_file} not found")
        return
    
    with open(scenes_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    scenes = data.get("scenes", [])
    current_count = len(scenes)
    
    if current_count >= target_count:
        print(f"INFO: Already has {current_count} scenes (target: {target_count})")
        return
    
    choice_types = ["risk_vs_reward", "time_vs_loot", "fatigue_vs_safety"]
    
    # Generate new scenes deterministically
    for scene_num in range(current_count + 1, target_count + 1):
        seed = f"scene_seed_v1|{scene_num}"
        choice_type = choice_types[_stable_mod(seed, len(choice_types))]
        
        # Deterministic text variants
        text_variant = _stable_mod(f"{seed}|text", 10)
        choice_variant = _stable_mod(f"{seed}|choice", 5)
        
        text_templates = [
            f"You encounter situation {scene_num}. The path ahead is uncertain.",
            f"A new challenge appears. Scene {scene_num} tests your resolve.",
            f"The journey continues. Scene {scene_num} offers choices.",
            f"An obstacle blocks your way. Scene {scene_num} requires decision.",
            f"The landscape changes. Scene {scene_num} presents options.",
            f"A fork in the path. Scene {scene_num} demands a choice.",
            f"Something catches your eye. Scene {scene_num} awaits.",
            f"The path narrows. Scene {scene_num} lies ahead.",
            f"A sign of danger. Scene {scene_num} requires caution.",
            f"Opportunity knocks. Scene {scene_num} offers rewards.",
        ]
        
        text = text_templates[text_variant % len(text_templates)]
        
        # Generate choices based on choice_type
        if choice_type == "risk_vs_reward":
            choices = [
                {"id": f"risk_high_{scene_num}", "label": "Take high risk (high reward)", "risk": 3, "reward": 4},
                {"id": f"risk_mod_{scene_num}", "label": "Take moderate risk (moderate reward)", "risk": 1, "reward": 2},
                {"id": f"risk_none_{scene_num}", "label": "Avoid risk (no reward)", "risk": 0, "reward": 0},
            ]
        elif choice_type == "time_vs_loot":
            choices = [
                {"id": f"time_fast_{scene_num}", "label": "Go fast (save time, miss loot)", "time_saved": 2, "loot": 0},
                {"id": f"time_balanced_{scene_num}", "label": "Balanced pace", "time_saved": 0, "loot": 1},
                {"id": f"time_slow_{scene_num}", "label": "Go slow (lose time, find loot)", "time_saved": -1, "loot": 2},
            ]
        else:  # fatigue_vs_safety
            choices = [
                {"id": f"fatigue_high_{scene_num}", "label": "High effort (high safety)", "fatigue": 2, "safety": 2},
                {"id": f"fatigue_mod_{scene_num}", "label": "Moderate effort", "fatigue": 1, "safety": 1},
                {"id": f"fatigue_none_{scene_num}", "label": "No effort (low safety)", "fatigue": 0, "safety": -1},
            ]
        
        scene = {
            "id": f"exp_scene_{scene_num:02d}",
            "text": text,
            "choice_type": choice_type,
            "choices": choices,
        }
        
        scenes.append(scene)
    
    data["scenes"] = scenes
    
    # Write back (canonical JSON)
    with open(scenes_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=False)
    
    print(f"SUCCESS: Expanded to {len(scenes)} scenes")


def main():
    """Main entry point."""
    import sys
    
    # Find repo root (assume script is in tools/)
    script_path = Path(__file__).resolve()
    repo_root = script_path.parent.parent
    
    if not (repo_root / "game" / "content").exists():
        print(f"ERROR: Could not find game/content/ directory (repo_root: {repo_root})")
        sys.exit(1)
    
    print("KROK 103: Content generator")
    print(f"Repo root: {repo_root}")
    print()
    
    # Expand dungeon rooms (if needed)
    print("Expanding dungeon rooms...")
    expand_dungeon_rooms(repo_root, target_count=27)
    print()
    
    # Expand expedition scenes (if needed)
    print("Expanding expedition scenes...")
    expand_expedition_scenes(repo_root, target_count=90)
    print()
    
    print("DONE: Content expansion complete")


if __name__ == "__main__":
    main()
