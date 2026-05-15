# Survival Extraction — Story, Player Guide & Feature Reference

This document is the **primary narrative and gameplay reference** for the current **Survival / Extraction** build. Technical architecture (modules, data flow, implementation notes) is in **`DOCUMENTATIE.md`**.
---

## Storyline (intro + setting)

The game opens with an **intro cutscene** . Summarized premise:

- **2029** — an outbreak (virus / lab accident — details left vague) collapses society within weeks: power grids down, cities empty.
- **Infected** are relentless pursuers; you survived and found an underground **Chamber** — thick walls, a heavy door, a few cans of food.
- **Supplies run out**; resources and hope lie **outside** in the ruins — along with the infected.
- Gameplay loop: **go out, scavenge, survive, return** — or die trying.

**Cutscene controls**

| Key | Action |
|-----|--------|
| **SPACE** / **ENTER** | If text still typing: finish slide; if slide complete: start fade to next slide |
| **ESC** | Skip entire intro and go to main menu |

After the cutscene (or skip), the **main menu** appears.

---

## Quick start

1. **Python**: 3.10+ recommended.
2. **Install** (from the `project` folder):

   ```bash
   pip install -r requirements.txt
   ```

3. **Run**:

   ```bash
   python main.py
   ```

   Entry: `main.py` → `game.main()` → `scene_manager.main()` → **intro** → **menu** → Chamber or World. The legacy arena in `game.py` is **not** this flow.

4. **Save**: JSON beside the game scripts (`save_system.py`; often `savegame.json`).

---

## Main menu

| Key | Action |
|-----|--------|
| **1** | Resume (if save exists) |
| **2** | New game (new `world_seed`, fresh run fields) |
| **3** | Restart save (delete save file, then new game) |
| **4** or **ESC** | Quit |
| **F11** or **Alt+Enter** | Fullscreen (logical 1280×720; display surface swapped via `SceneManager._screen_holder`) |

---

## Core game loop (gameplay)

1. **Chamber** — safe hub: permanent stash, weapons, ammo, upgrades, backpack. No enemies. Interior map is **44×22** tiles (wider workshop strip on the right).
2. **World** — procedural surface: zombies and loot scale with **distance from the Chamber**, hunger/thirst drain, extraction door on the **south** of the surface map.
3. **Safe return** — stand in the south **door trigger** ~0.5 s → `apply_safe_return` promotes carried weapons to `chamber_weapon_stash`, then Chamber scene loads with a **safe spawn** away from the exit trigger (no instant re-exit).
4. **Death outside** — run layer wiped (`apply_death_penalty`): backpack, carried weapons not in stash, loaded ammo. Permanent chamber data **unchanged**.

---

## Chamber (home base)

### Purpose

- Equip loadout from **chamber weapon stash** (primary / secondary / melee).
- Move items **backpack ↔ chamber stash** (stash survives death).
- Refill or **deposit ammo** vs `chamber_ammo_stash`.
- Buy **upgrades** (`chamber_upgrades`: storage, workbench, medical, generator, water filter, radio) paying from stash + ammo stash.

### Physical layout

- **Left**: open floor, **bed**, **command desk**.
- **Right**: supply zone, lockers, radio, med bay, **workbench**, props from `build_chamber_interior()` (`MapObject` + fallback drawing in `map.py`: `crate`, `locker`, `shelf_unit`, `radio_set`, `medkit_station`, `barrier`, `debris`).
- **Interaction**: each station has a **world-space `pygame.Rect`**. Press **E** when your rect overlaps (with small inflation in code). **Colored zone-outline rectangles** (full-size hitbox frames) are **not** drawn — small **procedural icons** (desk, med bay, locker, etc.) remain at station centers, and a **short text hint** appears when you walk **near** a zone. Map `MapObject` props stay the main scenery.

### Stations (E)

| Station | Opens |
|---------|--------|
| Bed | Quick save + toast |
| Command desk | Full **terminal** (toggle); default tab Loadout |
| Supply | Terminal → **Items** |
| Locker | Terminal → **Weapons** |
| Workbench | Terminal → **Upgrades** (cursor on workbench upgrade) |
| Med bay | Terminal → **Upgrades** (cursor on medical upgrade) |
| Radio | **Popup** (flavor + hints); **E** / **ESC** closes |
| Ammo rack | Terminal → **Ammo** |

### Terminal

- **TAB** / **[** / **]** — switch tabs.
- **ESC** — close terminal, or close radio popup first, or exit to menu from Chamber when nothing is open.

### Other keys in Chamber

| Key | Action |
|-----|--------|
| **Q** / **R** / **F** | Food / water / medkit from backpack (terminal closed) |
| **F11** / **Alt+Enter** | Fullscreen |

### Leaving the Chamber

- South **expedition** zone: dwell timer (~0.45 s) then transition to world; `_exit_zone_grace_s` on load avoids spawn overlap bugs.

### Optional audio

- `assets/sounds/chamber_ambient.wav` or `.ogg` — quiet loop; stopped on exit / quit (`_stop_ambient`).

---

## World (surface)

### Controls

| Input | Action |
|-------|--------|
| **W A S D** | Move |
| **Mouse** | Aim; **left click** hold to fire |
| **1 / 2 / 3** | Weapon slots |
| **Q / R / F** | Food / water / medkit from **backpack** |
| **L** | Toggle supply legend (click header) |
| **ESC** | Save + main menu |
| **F11** / **Alt+Enter** | Fullscreen |

### Survival

Hunger/thirst on HUD; upgrades can reduce drain on expeditions.

### Loot

- Categories: food, water, ammo types, medkits, weapon parts, batteries, scrap, rare tech, weapons.
- **Zone kinds** bias tables: store, car, military, hospital, police, lab (with `tier_boost`), hidden.
- **Distance** → tier (basic / military / rare) and quantities; **tech** gated by distance + rare tier.
- **Respawn queue** persisted on save; fires in-world after a long delay.

### Minimap

- With **radio** upgrade: pings for nearest zone anchors (colors by `zone_kind` in `ui_hud.py`).

### Extract & death

- South door overlap → Chamber + safe return.
- HP = 0 → `_death()` once, overlay, `apply_death_penalty`, return to Chamber.

---

## Saves & persistence

| Layer | Fields (concept) |
|-------|-------------------|
| **Permanent** | `chamber_weapon_stash`, `chamber_ammo_stash`, `chamber_stash`, `chamber_upgrades`, … |
| **Run** | `backpack`, `owned_weapon_ids`, `ammo`, world positions while `scene == "world"` |

`SAVE_VERSION` and migration live in `save_system.py`.

---

## Module map (where to change what)

| Area | Modules |
|------|---------|
| Intro + menu + routing | `scene_manager.py`, `main.py` → `game.py` |
| Chamber | `chamber.py`, `chamber_progression.py` |
| World | `world_scene.py`, `world_gen.py`, `world_manager.py` |
| Loot | `loot_system.py`, `loot_sprites.py` |
| Inventory | `inventory.py` |
| Save | `save_system.py` |
| HUD / minimap | `ui_hud.py` |
| Map props | `map.py`, `sprite_atlas.py`, `chunk_tilemap.py` |

---

## Recent design changes (changelog summary)

- **Intro cutscene** before menu (`SceneManager._cutscene_loop`, slides in `_SLIDES`).
- **Fullscreen** via `_screen_holder` + `toggle_fullscreen`; scenes take `List[Surface]` + `screen` property.
- **Chamber** widened to **44** columns; **station-based E** UX; terminal unchanged under the hood.
- **Station UI**: **removed** only the large **colored rectangle outlines** around interaction zones; **kept** small procedural **station icons** (bed/desk/crates/locker/radio/med/workbench/ammo labels) at station centers + **text hints** when the player is near.
- **Loot POIs**: hospital, police, lab, military, etc.; `build_zones_from_world`, `tier_boost_for_zone_kind` for lab respawns.
- **Death bugfix**: death penalty no longer runs from `handle_events` every frame (`world_scene._death()`).
- **HUD**: Chamber bottom bar with bars + hints; toasts top-center.

---

## Future improvements

(See also `VIITOR_IMPLEMENTARI.md`.)

- Pause menu, rebindable keys, options screen.
- Tutorial overlay post-intro.
- More audio/music; localization (EN/RO toggle).
- Tests for save/load and loot rolls; CI; PyInstaller build.
- Optional: expose legacy `game.py` arena as “Arcade” from menu.

---

## Contributing

- Match existing patterns (`SaveGame` dataclass, `SceneManager` display ownership).
- New loot: `ItemId`, `STACK_LIMITS`, `loot_sprites`, `loot_system` tables, HUD strings.
- New Chamber props: `build_chamber_interior` + station `Rect` + optional `map.py` fallback draw.

---

*Last updated: intro cutscene; Chamber keeps station icons, no colored zone-frame rectangles; 44-wide hub; Survival extraction loop.*
