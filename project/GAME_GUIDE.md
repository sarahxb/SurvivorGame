# Survival Extraction — Player Guide & Feature Reference

This document describes how to run the game, all major gameplay systems, controls, and planned improvements. For older technical notes about the original arena prototype, see `DOCUMENTATIE.md`. For an additional Romanian-language ideas list, see `VIITOR_IMPLEMENTARI.md`.

---

## Quick start

1. **Python**: 3.10+ recommended (uses modern type hints in some modules).
2. **Install**: from the `project` folder (where `requirements.txt` lives):

   ```bash
   pip install -r requirements.txt
   ```

3. **Run**:

   ```bash
   python main.py
   ```

   The entry point loads the **Survival / Extraction** flow (`scene_manager`), not the legacy standalone arena in `game.py`.

4. **Save file**: progress is stored as JSON in the project directory (see `save_system.py` / `savegame.json` when present).

---

## Main menu

| Key | Action |
|-----|--------|
| **1** | Resume (only if a save exists) |
| **2** | New Game (new world seed + fresh run state) |
| **3** | Restart save (deletes save file, then starts fresh) |
| **4** or **ESC** | Quit |
| **F11** or **Alt+Enter** | Toggle fullscreen (logical resolution 1280×720) |

---

## High-level loop

1. **Chamber** — safe hub: permanent stash, weapons, ammo, upgrades, backpack prep. No enemies.
2. **World** — procedural open map: zombies scale with distance from the Chamber, loot, survival (hunger/thirst), death penalty if you die outside.
3. **Return** — stand in the **south door zone** on the surface (~0.5 s) to enter the Chamber alive; carried weapons are promoted to the permanent weapon stash.
4. **Death outside** — run loot is lost (backpack emptied, run weapons not in the Chamber stash removed, loaded ammo cleared). Chamber stash, chamber ammo, and upgrades stay.

---

## Chamber (home base)

### Purpose

- Prepare loadout before expeditions.
- Move items between **backpack** (goes with you outside) and **chamber stash** (survives death).
- Manage **chamber weapon stash** and equip weapons into slots (primary / secondary / melee).
- Pull **ammo** from the chamber ammo stash into your carried ammo, or deposit carried ammo back.
- Buy **upgrades** with resources from the stash (storage, workbench, medical, generator, water filter, radio).

### Layout (stations)

Interactables are grouped on the **right**; the **left** stays open for movement. Walk near a zone and press **E** (labels appear when you are close).

| Station | Key | What it opens |
|---------|-----|----------------|
| **Bed** | **E** | Quick save + toast |
| **Command desk** | **E** | Full **terminal** (toggle). Default tab: Loadout |
| **Supply crates** | **E** | Terminal → **Items** (backpack ↔ stash) |
| **Weapon locker** | **E** | Terminal → **Weapons** |
| **Workbench** | **E** | Terminal → **Upgrades** (cursor on workbench line) |
| **Med bay** | **E** | Terminal → **Upgrades** (cursor on medical line) |
| **Radio desk** | **E** | Small **popup** (flavor + hints); **E** / **ESC** to close |
| **Ammo rack** | **E** | Terminal → **Ammo** |

### Terminal (when open)

- **TAB** / **[** / **]** — cycle tabs (Loadout, Weapons, Items, Ammo, Upgrades).
- **ESC** — close terminal (or close radio popup first if open).
- Tab-specific keys are shown in the terminal panels (e.g. Items: **UP/DOWN** row, **LEFT/RIGHT** slot, **ENTER** move one, **A** move all).

### Other Chamber keys

| Key | Action |
|-----|--------|
| **Q** / **R** / **F** | Use **food** / **water** / **medkit** from backpack (when terminal is closed) |
| **F11** / **Alt+Enter** | Fullscreen toggle |
| **ESC** | Close popup/terminal, or return to main menu (saves first) |

### Leaving the Chamber

- Walk into the **green south “expedition” zone** and stay ~0.45 s (no key). You spawn on the surface near the door.
- A short **grace** after loading prevents instant re-trigger if spawn overlaps the door zone.

### Atmosphere (optional)

- If you add `assets/sounds/chamber_ambient.wav` or `chamber_ambient.ogg`, a quiet loop may play in the Chamber and stops when you leave.

---

## World (surface)

### Movement & combat

| Input | Action |
|-------|--------|
| **W A S D** | Move |
| **Mouse** | Aim; **left button** hold to fire (if the current weapon can shoot) |
| **1 / 2 / 3** | Switch weapon slots |
| **ESC** | Save and return to main menu |
| **F11** / **Alt+Enter** | Fullscreen |

### Survival

- **Hunger** and **thirst** drain over time outside; values are shown on the HUD.
- **Q** — eat **food** from backpack (if any).
- **R** — drink **water**.
- **F** — use **medkit** (heals up to effective max HP, which can rise with Chamber medical upgrades).

### Loot

- Pickups use sprites; glow varies by item type.
- **Loot zones** (stores, cars, military, hospitals, police, labs, hidden stashes) bias different item categories.
- **Distance** from the Chamber affects **tier** (basic / military / rare) and quantities; rare tech is gated far from home.
- Collected loot can **respawn** after a long random delay (same zone).
- **L** — toggle supply **legend** (click header works too).

### Minimap & radio

- With the **radio / scanner** upgrade, the minimap can show **colored pings** for nearby loot zone types.

### Extract (return alive)

- South **door** footprint on the minimap; stand in the overlap zone ~0.5 s to **enter Chamber** safely and promote carried weapons to the stash.

### Death

- If HP hits zero outside: summary overlay, **run loot** wiped per save rules, then you respawn in the Chamber. Permanent progression (stash, chamber ammo, upgrades) remains.

---

## Saves & persistence

### Permanent (survives death)

- `chamber_weapon_stash`, `chamber_ammo_stash`, `chamber_stash` (items), `chamber_upgrades`, and related meta.

### Run / expedition (lost on death outside)

- Backpack contents, weapons carried that are **not** in the chamber stash, loaded ammo, world position while `scene == "world"`.

### Files

- Save path is managed by `save_system.py` (typically next to the game scripts). **Restart save** from the menu deletes it.

---

## Technical / module map (Survival build)

| Area | Main modules |
|------|----------------|
| Menu & routing | `scene_manager.py`, `main.py` |
| Chamber | `chamber.py`, `chamber_progression.py` |
| World | `world_scene.py`, `world_gen.py`, `world_manager.py` |
| Loot | `loot_system.py`, `loot_sprites.py` |
| Player / combat | `player.py`, `weapons.py`, `bullet.py`, `enemy.py` |
| Inventory | `inventory.py` |
| Save | `save_system.py` |
| UI | `ui_hud.py` |
| Map / props | `map.py`, `chunk_tilemap.py`, `sprite_atlas.py` |

---

## Future improvements & ideas

Below is a consolidated backlog (gameplay, UX, content, tech). Items are not committed roadmap order.

### UX & flow

- In-game **pause** (e.g. **P**) that freezes simulation but keeps a blurred snapshot or static panel.
- **Rebindable keys** and a proper **Options** screen (volume, fullscreen, sensitivity).
- **Tutorial** first-run overlay for Chamber stations and surface extract loop.
- **Controller** support (gamepad aim assist optional).

### Chamber & meta

- Separate **“deposit box”** UI from the full item tab for faster dump-after-run.
- **Visual upgrade tiers** on props (workbench clutter, med bay gear) as upgrades level up.
- **Crafting** recipes consuming scrap / tech modules (beyond upgrade costs only).

### World & content

- **Named POIs** on the minimap, quest hooks, or faction stash drops.
- **Day/night** or weather affecting zombie density and loot weights.
- **Boss / elite** encounters at military / lab sites.
- **Vehicles** or limited fast travel with fuel cost.

### Combat & loot

- **Reload** / magazine model per weapon family.
- **Throwable** or **melee charge** moves.
- More **weapon families** and attachment slots (using `weapon_parts`).

### AI

- Smarter **pathfinding** in dense ruins (e.g. A* on a coarse grid) with performance caps.
- Zombie **variants** (sprint, scream, acid pool on death).

### Audio & presentation

- **Music** loops (menu + world) with separate volume from SFX.
- More **positional** or **ambient** surface layers (wind, distant gunfire).
- **Localized** UI (full EN/RO toggle) instead of mixed strings.

### Engineering

- **Settings JSON** (volume, last fullscreen state).
- **Tests** for `save_system`, loot rolls, tier curves (pytest, headless).
- **CI** + **packaging** (PyInstaller / zip release).
- **Credits / licenses** file for third-party fonts and sprites.

### Legacy prototype

- The original **arena horde** mode in `game.py` is still present for reference; it is **not** started by `main.py` today. Optional: merge into menu as “Arcade mode” or remove to reduce confusion.

---

## Contributing / extending

- Prefer matching existing patterns (dataclasses for save payload, `SceneManager` for display surface holder + fullscreen).
- New Chamber props: add `MapObject` entries in `build_chamber_interior` and matching interaction rects in `ChamberScene`; add fallback draw branches in `map.py` if the atlas has no PNG for the new key.
- New loot types: extend `ItemId` + `STACK_LIMITS` in `inventory.py`, sprites in `loot_sprites.py`, tables in `loot_system.py`, and HUD strings in `world_scene.py` / `ui_hud.py`.

---

*Last updated to reflect the Survival / Extraction flow (Chamber hub, procedural world, loot tiers, stations, fullscreen).*
