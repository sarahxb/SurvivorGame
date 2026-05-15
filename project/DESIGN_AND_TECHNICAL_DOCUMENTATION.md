# Survival Extraction — Game Design and Technical Documentation

**Version:** Current Development Build  
**Engine:** Python 3.10+ / pygame-ce  
**Genre:** Top-down survival extraction

---

## Table of Contents

1. [Game Overview](#1-game-overview)
2. [Storyline and Lore](#2-storyline-and-lore)
3. [Core Gameplay Loop](#3-core-gameplay-loop)
4. [Chamber System](#4-chamber-system)
5. [World Generation](#5-world-generation)
6. [Zombie AI System](#6-zombie-ai-system)
7. [Loot and Supplies System](#7-loot-and-supplies-system)
8. [Weapons and Combat](#8-weapons-and-combat)
9. [Survival Mechanics](#9-survival-mechanics)
10. [Audio and Atmosphere](#10-audio-and-atmosphere)
11. [Technical Architecture](#11-technical-architecture)
12. [Save System](#12-save-system)
13. [Future Features](#13-future-features)

---

## 1. Game Overview

**Survival Extraction** is a top-down 2D survival game built with Python and pygame-ce. The player controls a lone survivor navigating a procedurally generated post-apocalyptic open world, scavenging resources, fighting the infected, and returning alive to their underground base.

**Core concept.** Every expedition is a calculated risk. The player exits the safety of an underground bunker (the Chamber), travels into increasingly dangerous territory, and must decide when they have enough loot to extract safely. Dying on the surface means losing everything carried on that run, but the permanent base and its upgrades remain intact.

**Gameplay style.** The game blends extraction shooter mechanics with survival resource management. Combat is real-time and directional. Movement is WASD with mouse aiming. The world scales in difficulty with distance from the safe zone, rewarding exploration while punishing recklessness.

**Player experience goals.**
- Tension on every expedition: the question is always "can I push further, or should I head back now."
- Meaningful progression: every safe return improves the base, making future runs more capable.
- Environmental dread: darkness, distant sounds, and the sense that the infected are never far away.
- Clear feedback: the HUD communicates threat level, survival stats, and supplies at a glance.

**Atmosphere and tone.** Bleak and grounded. Society collapsed in 2029 and nothing has been rebuilt. The world is ruined city blocks, overgrown roads, and abandoned vehicles. The soundtrack and ambient audio reinforce isolation. The Chamber is the only place that feels safe, and even it is running out of supplies.

---

## 2. Storyline and Lore

### The Outbreak

The year is 2029. The specific cause of the collapse is deliberately left ambiguous — a virus, a bioweapon, a laboratory accident. Within 58 days of the first confirmed infection, power grids failed, governments went silent, and cities emptied. The infected do not behave like the sick. They feel no pain, do not tire, and do not stop. They seek movement, sound, and warmth. They are not dead. They are simply no longer human.

### The World State

The surface is a patchwork of ruins. Roads still exist but are littered with abandoned cars. Buildings have been looted or collapsed. Some structures — military checkpoints, police stations, hospitals, research laboratories, convenience stores — still hold supplies if you can reach them. There are no other survivors in the current build. The world is silent except for wind, footsteps, and the sounds of the infected.

### The Player

The player character is a survivor of unspecified background. The game opens with a series of narrative text slides establishing the premise: you woke up, you survived, you found the Chamber. You do not know why you made it when others did not. You are not a soldier. You are not a hero. You are just still alive.

### The Chamber

The Chamber is an underground reinforced room discovered by the player after the collapse. It has thick concrete walls, a heavy door, and enough infrastructure to sustain one person for a limited time. It serves as the player's respawn point, permanent storage, crafting hub, and the only true safe zone in the game. There are no enemies inside. All progression upgrades are tied to the Chamber. Losing a run hurts, but the Chamber always remains.

### Long-Term Survival Goals

The implied goal of the game is survival itself. Each expedition brings back resources that extend how long the player can keep living — food, water, medicine, weapons. Chamber upgrades make future expeditions more efficient. There is no stated end condition in the current build; the game is intended as an ongoing survival experience where the player pushes further and further into the danger zones, accumulating better equipment and uncovering more of the world.

---

## 3. Core Gameplay Loop

```
Prepare in Chamber
      |
      v
Exit to World (south door)
      |
      v
Explore the Surface
      |
      v
Fight the Infected / Avoid Threats
      |
      v
Collect Loot
      |
      v
Manage Hunger, Thirst, HP
      |
      v
Return to Chamber (south door, dwell ~0.5 s)
      |
      v
Safe Return Promotion (weapons become permanent)
      |
      v
Upgrade Chamber
      |
      v
Repeat
```

### Risk vs Reward

The further the player travels from the Chamber, the better the loot becomes — but also the more numerous and dangerous the infected. At low threat levels (near the door), encounters are sparse and loot is basic: pistol ammunition, food, water. At maximum threat (deep zones), military-grade and rare weapons spawn, but groups of 10 to 15 infected can converge on the player at once.

Death on the surface destroys all run loot: carried weapons not yet in the permanent stash, loaded ammunition, and backpack contents. The permanent Chamber stash, Chamber upgrades, and any ammo already deposited there are untouched. This creates meaningful decisions about when to extract.

### Extraction-Style Gameplay

The extraction mechanic is deliberate and requires a physical action: standing in the south door trigger zone for roughly half a second. This prevents accidental extraction and creates the "extraction moment" where the player must commit. Being chased by infected while trying to extract is one of the core tension scenarios.

### Permanent Progression

Weapons carried back alive are promoted from the run layer to the permanent Chamber weapon stash. This is the only way to accumulate a durable arsenal. The Chamber upgrade system (six categories: storage, workbench, medical, generator, water filtration, radio) provides compounding advantages: more backpack slots, higher max HP, reduced survival drain, better loot tier rolls, and minimap scanning.

---

## 4. Chamber System

### Purpose

The Chamber is the player's only safe zone. No infected can enter. All permanent progression occurs here. The player prepares each expedition by selecting a loadout from the weapon stash, managing their backpack, topping up ammunition, and spending resources on upgrades.

### Physical Layout

The Chamber interior is a 44-column by 22-row tile map. The left side contains the bed and the command desk (the main interaction point for the terminal UI). The right side hosts the workshop strip: supply crates, a weapons locker, a radio set, a medical station, a workbench, and an ammunition rack. Each station has a world-space rect; pressing E when the player is within range opens the relevant terminal tab or a context popup. Small procedural icons are drawn at each station (desk monitor, cross for the med bay, bullets on the ammo rack, etc.) to orient the player. Full-size colored outlines around station zones are not displayed.

### Stations and Interactions

| Station | Interaction |
|---------|-------------|
| Bed | Quick save with confirmation toast |
| Command Desk | Opens or toggles the full terminal (default: Loadout tab) |
| Supply Crates | Terminal, Items tab (backpack / stash transfer) |
| Weapons Locker | Terminal, Weapons tab (loadout selection from stash) |
| Workbench | Terminal, Upgrades tab (cursor pre-set to workbench row) |
| Medical Station | Terminal, Upgrades tab (cursor pre-set to medical row) |
| Radio | Small popup with flavor text and supply hints |
| Ammo Rack | Terminal, Ammo tab (load / deposit ammo) |

### Terminal

The terminal is a tab-based UI panel:
- **Loadout**: select the primary, secondary, and melee weapon from the permanent stash.
- **Weapons**: view and manage the permanent weapon stash.
- **Items**: transfer consumables and materials between the backpack and the chamber stash.
- **Ammo**: move loaded ammo between the player's magazine counts and the chamber ammo stash.
- **Upgrades**: purchase permanent upgrades using stash resources.

Tab switching uses TAB, `[`, or `]`. ESC closes the terminal (or closes a popup first).

### Respawn

When the player dies on the surface, they respawn inside the Chamber at a safe interior position, well away from the exit trigger. The permanent data layer is fully intact. Run loot is destroyed before the respawn. The player must re-equip from the stash before the next expedition.

### Upgrade System

Six upgrade categories are available, each with a maximum level:

| Upgrade | Max Level | Effect |
|---------|-----------|--------|
| Storage Bay | 3 | +8 stash slots and +2 backpack slots per level |
| Weapon Workbench | 4 | Better loot tier rolls away from the Chamber; +12% max carried ammo per level |
| Medical Station | 4 | +15 max HP per level; passive healing while inside the Chamber |
| Generator / Power | 4 | Reduces hunger and thirst drain during expeditions |
| Water Filtration | 4 | Additional thirst drain reduction, stacks with generator |
| Radio / Scanner | 3 | Minimap shows pings for nearby supply zone types |

Upgrades cost stash resources (food, water, medkits, ammo). All costs are paid from the permanent stash, not the backpack, so the player must store resources before purchasing.

### Safe Zone Mechanics

A 520-pixel radius safe bubble is maintained around the Chamber entrance on the surface map. Any infected found inside this bubble are purged. For 18 seconds after the player exits the Chamber, no new infected spawn nearby. This prevents the experience of being immediately swarmed upon exit.

---

## 5. World Generation

### Procedural Generation

The surface map is generated at game start from an integer seed stored in the save file. The map is 260 columns by 175 rows at 32 pixels per tile (8320 x 5600 pixels total). Using the seed guarantees the same map layout on every play session with the same save file. A new game generates a new random seed.

The generation algorithm:
1. Fills the grid with grass, concrete, and cracked concrete floor tiles based on a probability distribution.
2. Carves primary roads: three-tile-wide horizontal and vertical highways through the center of the map.
3. Carves a secondary road grid at a fixed step interval to prevent isolated dead-end regions.
4. Places ruined building boxes (hollow rectangles with interior open space) as loot zones, with guaranteed doorways toward the nearest road cell.
5. Tags building interiors for loot spawning (stores, hospitals, police stations, military sites, labs, hidden caches).
6. Runs a BFS reachability flood-fill from the Chamber entrance to build a mask of all accessible tiles, used to prevent loot from spawning in unreachable pockets.
7. Places abandoned vehicle objects along roads as secondary loot anchors.
8. Re-carves all primary roads after ruin placement to ensure buildings never fully wall off arterial routes.

The Chamber entrance door is positioned on the south wall of the map at the horizontal center.

### Chunk Loading

The map uses a `TileChunkCache` for rendering. The map is divided into 24x24-tile chunks. Chunks are baked into `pygame.Surface` objects on demand and cached. The camera culls rendering to only visible chunks, avoiding the cost of drawing thousands of tiles per frame. An LRU-style eviction keeps the cache at a maximum of 180 chunks.

### Zone Difficulty Scaling

Distance from the Chamber entrance is the primary threat axis. The `danger_from_chamber` function normalizes distance to a 0.0–1.0 scalar, ramping from 0 at the door to 1.0 at roughly 4,200 pixels away (clipped at maximum 1.0 beyond that). This scalar drives:
- Zombie spawn counts and aggression.
- Loot tier selection (basic, military, rare).
- Zombie type weighting (slow vs. fast vs. tank).

### Loot Distribution

Loot is distributed at generation time across the zone anchors, weighted by distance and zone type. Zones close to the Chamber receive very little loot (weight multiplied by 0.17 if within 700 pixels). Military, lab, hospital, and police zones carry higher spawn weights. The workbench upgrade adds bonus tier steps to distant rolls. The full loot set is generated once per seed and cached; each play session restores from the template.

---

## 6. Zombie AI System

### Zombie Variants

Three infected types are present:

| Type | Speed | HP | Damage | Role |
|------|-------|----|--------|------|
| Slow | 78 px/s | 38 | 9 per hit | Common grunt; easiest to avoid |
| Fast | 158 px/s | 20 | 7 per hit | Flanker; low HP but hard to kite |
| Tank | 52 px/s | 95 | 14 per hit | Bulky; absorbs heavy fire |

All types scale with a `wave_scale` factor that increases with distance from the Chamber (0.78 near the door, up to 1.46 in deep zones), raising both HP and effective speed.

### Wandering Behavior

When the player is outside detection range, infected wander. Their wander target is updated on a random timer (0.8 to 2.2 seconds) with a jitter offset. In low-threat zones (below 22% danger), wander targets are fully random with no directional bias toward the player, preventing accidental convergence near the Chamber. In higher-threat zones, the wander target biases toward the player at moderate weight, meaning distant infected will slowly drift toward the action over time.

### Detection and Chase

Detection range scales with the local danger level: at zero threat the base detect radius is roughly 38% of the maximum, expanding to the full 100% at maximum threat. This means infected near the Chamber door notice the player only when quite close, while infected in deep danger zones will begin chasing from much further away.

If a gunshot occurs within 520 pixels of an infected, its detection radius temporarily increases by 38%, simulating the infected being attracted by noise. This discourages reckless automatic fire in dense areas.

Once within detection range, the infected moves directly toward the player at full speed with a small aggression multiplier that also scales with danger level.

### Obstacle Steering

All infected use a tile-based steering avoidance system (`move_and_slide_world`) that slides their movement vector along walls rather than stopping. A stuck detection system monitors position over 0.7 seconds; if the infected has barely moved, it forces a new wander target to prevent permanent pathing lock.

### Population Scaling

The number of infected near the player is governed by the threat level at the player's current position:

- Below 8% threat: 0 infected.
- Below 18% threat: 1 infected.
- Below 30% threat: 2 infected.
- At 100% threat: approximately 15 infected.

Infected are counted within a 1,180-pixel radius of the player. Spawning occurs in a ring at 240 to 1,050 pixels from the player (radius narrows in low-threat zones to prevent distant infected appearing close). Up to two infected may spawn per tick when the deficit is large.

### Contact Damage

Infected deal damage on physical overlap with the player. Each infected type has a contact cooldown of 0.55 seconds to prevent frame-rate-dependent damage stacking. Knockback is applied to both the player and the infected on contact.

---

## 7. Loot and Supplies System

### Loot Categories

| Item ID | Description |
|---------|-------------|
| food | Restores hunger |
| water | Restores thirst |
| medkit | Restores 36 HP when used from backpack |
| ammo_pistol | Pistol rounds |
| ammo_shotgun | Shotgun shells |
| ammo_smg | SMG magazine rounds |
| ammo_rifle | Rifle cartridges |
| ammo_sniper | Sniper long cartridges |
| weapon_parts | Upgrade crafting material |
| battery | Electronic upgrade material |
| scrap | General crafting material |
| tech_module | Rare pre-war technology; gated by distance and tier |
| weapon_* | World-spawnable firearm pickups (pistol through sniper) |

The knife is a permanent starter weapon and never spawns as a world pickup.

### Zone Type Loot Biases

Each zone type skews its loot table toward a category:
- **Store**: food, water, medkits.
- **Car**: ammo, weapon parts.
- **Military**: heavy ammo, rare weapons, batteries.
- **Hospital**: medkits, food, water, tech modules.
- **Police**: pistol/shotgun ammo, weapon parts, batteries.
- **Lab**: tech modules, scrap, rare ammo; has an inherent tier boost.
- **Hidden cache**: all categories with a lean toward rare items.
- **Roadside**: basic supplies only.

### Tier System

Distance from the Chamber determines which tier of item can roll:
- 0–18% of maximum distance: BASIC (pistol ammo, food, water, scrap).
- 18–55%: MILITARY (shotgun/SMG ammo, medium weapons, batteries).
- 55–100%: RARE (rifle/sniper ammo, top weapons, tech modules).

The Weapon Workbench upgrade bumps effective tier by one or two steps for zones beyond 780 pixels, rewarding early investment.

### Inventory and Stacking

Items use a slot-based inventory with per-type stack limits (e.g. food: 20 per slot, pistol ammo: 120 per slot). Both the backpack and the chamber stash use this system. The backpack starts at 24 slots and grows with the Storage Bay upgrade. The chamber stash starts at 32 slots with the same growth curve.

### Loot Respawn

Collected pickups are entered into a `LootRespawnQueue` persisted in the save file. After a randomised delay (minimum 600 seconds of in-world time, with a several-hour upper bound), the pickup respawns at a randomised position within the original zone radius. This prevents permanent map depletion on long play sessions.

---

## 8. Weapons and Combat

### Weapon Slots

The player carries at most three weapons, one per slot:
- **Slot 1 (Primary)**: shotgun, SMG, assault rifle, or sniper rifle.
- **Slot 2 (Secondary)**: pistol.
- **Slot 3 (Melee)**: knife (starter; always available; needs no ammo).

Keys 1, 2, and 3 switch between slots. The loadout is assembled in the Chamber terminal from the permanent weapon stash before each expedition.

### Weapon Stats

| Weapon | Damage | Fire Rate | Spread | Ammo Cap | Pellets | Tier |
|--------|--------|-----------|--------|----------|---------|------|
| Knife | 22 | 0.32 s | Minimal | None | 1 | Basic |
| Pistol | 18 | 0.22 s | Low | 60 | 1 | Basic |
| Shotgun | 11 | 0.65 s | Wide | 40 | 7 | Military |
| SMG | 9 | 0.06 s | Medium | 120 | 1 | Military |
| Assault Rifle | 14 | 0.09 s | Low-Med | 90 | 1 | Rare |
| Sniper Rifle | 78 | 1.05 s | Minimal | 12 | 1 | Rare |

All damage and fire-rate values are per-pellet. The shotgun fires 7 pellets per shot for a potential total of 77 damage at point-blank range.

### Ammo System

Ammo is tracked per weapon family (not per weapon instance). Loaded ammo (in the player's magazine counts) is separate from backpack ammo. The player can reload from their backpack using X. Ammo deposited in the chamber ammo stash persists permanently. Loaded ammo is lost on death; stashed ammo is not.

The Weapon Workbench upgrade increases maximum carried ammo capacity by 12% per level.

### Recoil and Spread

Each weapon has a spread value (half-cone in radians) applied randomly per bullet. Recoil is a visual aim kick added to the aim angle on fire. Camera shake is triggered on each shot, with the shotgun producing stronger shake than other weapons. Muzzle flash, smoke, and shell casing particles are emitted on fire.

### Run Loot Risk

Weapons found during a run are carried in the run loot layer. If the player dies before reaching the extraction door, these weapons are lost. Only weapons in the permanent stash (deposited via safe return or stored in the Chamber before the expedition) survive death. This makes the decision to push further genuinely consequential when carrying a rare weapon found mid-run.

---

## 9. Survival Mechanics

### Hunger and Thirst

Both hunger and thirst start at 100.0 and drain continuously while on the surface. Hunger drains at 0.11 units per second base rate; thirst drains at 0.14 units per second base rate. In the Chamber, neither stat drains. These rates lead to critical levels in roughly 10 to 15 minutes of uninterrupted surface time, creating a soft time pressure on expeditions.

The Generator upgrade reduces hunger drain; the Water Filtration upgrade reduces thirst drain, and they stack multiplicatively. At maximum level combination, a player can remain on the surface significantly longer before reaching danger levels.

### Penalties

When the lower of hunger or thirst falls below 45, movement is slowed proportionally (up to 12% slow at the 25-unit boundary). Below 25, a health penalty of up to 3 HP per second begins, and movement slow increases to 35%. At zero HP the player dies.

### Consumables

| Item | Key | Effect |
|------|-----|--------|
| Food | Q | Restores 36 hunger |
| Water | R | Restores 40 thirst |
| Medkit | F | Restores 36 HP |

Consumables are used from the backpack. All three are usable both on the surface and inside the Chamber. The backpack must contain the item; otherwise the action produces a toast notification with no effect.

### Health

Base maximum HP is 100. Each level of the Medical Station upgrade adds 15 HP, for a maximum of 160 HP at level 4. Inside the Chamber, the Medical Station provides passive healing at a rate of 0.28 to 1.38 HP per second depending on upgrade level. Healing does not occur on the surface through the base system; only medkit consumables restore HP during expeditions.

---

## 10. Audio and Atmosphere

### Ambient Tracks

The game uses two scene-based ambient music tracks:
- **Surface map**: a looping underground/industrial ventilation rumble plays at 38% volume while the player is on the open world. It cuts immediately when the player returns to the Chamber.
- **Chamber**: a suspense track (`suspense.mp3`) plays at 36% volume on loop while inside the Chamber. It cuts when the player exits to the surface.

Both tracks use `pygame.mixer.music` for streaming playback, which avoids loading the full file into memory.

### Sound Effects

| Event | Sound |
|-------|-------|
| Gunshot (any ranged weapon) | Distinct gunshot SFX (Nova sound library) |
| Knife hit on infected | Dedicated melee contact sound (prefix `573299__samuel*`) |
| Enemy hit (all other weapons) | Standard hit sound |
| Enemy killed | Explosion / splatter sound |
| Footstep | Periodic footstep on movement |
| Chamber ambient | Optional `chamber_ambient.wav` or `.ogg` if the BGM track is absent |

All sounds degrade gracefully: if a file is missing, the slot silently goes unused.

### Visual Atmosphere

- Lighting overlay with adjustable darkness alpha driven by time of day (sinusoidal cycle) and local threat level.
- Flashlight cone centered on the player with soft falloff.
- Muzzle flash triggers a brief brightness spike on the lighting overlay.
- Blood decals placed on death, capped at 320 visible, with alpha fade.
- Particle effects: foot dust on grass and cracked tiles, muzzle smoke, shell casings, blood splatter, hit sparks, bullet trails.
- Damage vignette: red border fade-in on the screen when the player takes damage.
- Fog overlay: soft circular gradient around the player that blends with the world.

### Environmental Storytelling

The world design implies narrative without stating it explicitly. Abandoned vehicles on roads suggest a failed mass evacuation. Ruined buildings with cracked interiors suggest looting or structural collapse. The Chamber itself — its bed, radio, workbench, and med bay — tells the story of a person trying to maintain some semblance of structure in collapse. The radio popup uses flavor text to reinforce this tone.

---

## 11. Technical Architecture

### Technologies

- **Language**: Python 3.10+
- **Rendering**: pygame-ce (community edition of pygame; uses C-accelerated Vector2)
- **Data format**: JSON (save files)
- **Target resolution**: 1280x720 (fullscreen via exclusive mode at the same logical resolution)
- **Target framerate**: 120 FPS (world scene), 144 FPS (arena prototype)

### Project Structure

```
project/
  main.py                    Entry point; delegates to scene_manager
  scene_manager.py           Main loop: menu, routing, world cache, scene lifetime
  game.py                    Legacy standalone arena (not the main flow)
  chamber.py                 Chamber interior scene
  world_scene.py             Open world surface scene
  world_gen.py               Procedural map generation
  world_manager.py           Threat / danger scaling utility
  world_runtime_cache.py     World generation and loot caching (per seed)
  chunk_tilemap.py           Tile chunk baking and LRU cache
  map.py                     TileMap dataclass, MapObject, constants
  loot_system.py             Zone anchors, loot distribution, respawn queue
  loot_sprites.py            Loot pickup sprite rendering and glow effects
  inventory.py               Slot-based stackable inventory
  save_system.py             SaveGame dataclass, JSON persistence, death/return logic
  chamber_progression.py     Upgrade definitions, effect formulas
  player.py                  Player movement, weapons, aiming, hitbox
  enemy.py                   Zombie AI (three types), wander, chase, steer
  bullet.py                  Bullet kinematics, tile collision, weapon_id tracking
  weapons.py                 Weapon catalog, tiers, slots, ammo mapping
  survival_system.py         Hunger/thirst drain, penalties
  animation.py               Frame-based surface animation with delta time
  camera.py                  Smooth follow camera, screen shake, zoom
  aiming.py                  Aim line, crosshair, shotgun spread cone rendering
  lighting_overlay.py        Per-frame lighting surface, flashlight, muzzle flash
  particles.py               Particle system (dust, blood, shells, trails)
  render_utils.py            Shadow blitting utility
  sprite_atlas.py            Sprite sheet loading, atlas lookups, procedural fallbacks
  asset_manager.py           Preload and cache all images and sounds from assets/
  collision.py               AABB move-and-slide helpers
  ui_hud.py                  HUD drawing: survival bars, minimap, controls panel
  assets/
    sounds/                  All audio files
    player/                  Player sprite sheets
    enemies/                 Enemy sprite sheets
    tiles/                   Floor and wall tile sprites
    objects/                 Map object sprites
    items/                   Loot pickup sprites
    ui/                      HUD and UI sprites
    particles/               Particle effect sprites
```

### Rendering System

Each frame:
1. The tile chunk cache draws only visible chunks (camera-culled).
2. World objects are sorted by Y coordinate and drawn in order for pseudo-depth.
3. Enemies, player, and bullets are drawn on top.
4. Particle effects are drawn above entities.
5. The lighting overlay is composited over the world with additive blending for the flashlight.
6. Damage vignette and fog are applied.
7. The HUD (survival bars, minimap, weapon info, threat percentage) is drawn last.
8. The crosshair is drawn at mouse position above all other elements.

The camera tracks the player with configurable smooth following (`smoothing=11.0`). Screen shake uses a decaying random offset added to the camera transform. World-to-screen and screen-to-world transforms are provided by the `Camera` class.

### Chunk System

`TileChunkCache` divides the tile map into 24x24-tile chunks. Each chunk is baked into a single `pygame.Surface` on first access and kept in a dictionary. The cache evicts least-recently-used chunks when the count exceeds 180 to bound memory use. Chunk baking blits floor and wall tiles from the sprite atlas; if the atlas is unavailable, a solid color fallback is used.

### Asset Manager

`AssetManager` preloads all image and sound files from the `assets/` subdirectories at startup. Images are loaded with `convert_alpha()`. Sounds use `pygame.mixer.Sound`. All resources are keyed by their posix-style relative path (e.g. `sounds/hit.wav`). Case-insensitive lookup variants are also registered. Runtime-generated surfaces (procedural atlas entries) can be registered via `register_procedural`. Long ambient music tracks are not preloaded through this system; they stream via `pygame.mixer.music`.

### World Generation Cache

`world_runtime_cache.py` stores a fully generated world (tile map, chamber center, entrance trigger, loot zones, wall rects, loot template) keyed by seed. On first scene load for a given seed the world is generated once; subsequent Chamber-to-surface transitions reuse the cached data, eliminating the regeneration hitch. A cloned loot list is created from the template on each scene creation so pickup state is not shared between sessions. The cache is invalidated on New Game and Restart.

### Animation System

`Animation` wraps a list of `pygame.Surface` frames and advances through them based on delta time and a target FPS. It supports looping and one-shot playback. The `done` property signals when a non-looping animation has completed its last frame. All animations run in game time (dt-driven) rather than wall clock time, so pause or slow-motion would be handled consistently.

---

## 12. Save System

### Overview

Save data is stored as a single JSON file (`savegame.json`) in the project directory. All data is encapsulated in a `SaveGame` dataclass. Load and save operations are handled by `save_system.py`.

### Two Layers of Progression

**Permanent layer** (survives death, lives in the Chamber):
- `chamber_weapon_stash`: list of weapon IDs the player permanently owns.
- `chamber_ammo_stash`: dictionary of weapon-family to stored ammo count.
- `chamber_stash`: the Chamber item storage grid (slot list).
- `chamber_upgrades`: dictionary of upgrade key to current level.

**Run-loot layer** (lost on death):
- `owned_weapon_ids`: weapons currently carried on the expedition.
- `ammo`: loaded ammo per weapon family.
- `backpack`: the player's carried item grid.

### Scene State

The `scene` field (`"chamber"` or `"world"`) determines which scene loads on resume. Separate `world_player_x/y` and `chamber_player_x/y` coordinate pairs prevent position bleed between scenes. If world coordinates are negative on world scene creation, the player is placed at the Chamber exit for a fresh expedition start.

### Safe Return

When the player stands in the south door trigger for ~0.5 seconds on the surface, `apply_safe_return` is called before the Chamber scene loads. Any weapon in `owned_weapon_ids` that is not already in `chamber_weapon_stash` is promoted to the permanent stash. This promotion summary is passed to the Chamber scene and displayed as a toast notification on the first frame.

### Death Handling

When player HP reaches zero on the surface, `apply_death_penalty` is called once:
- `owned_weapon_ids` is reset to `["knife"]` (the permanent starter melee).
- `ammo` is reset to zeros for all weapon families.
- `backpack` is cleared.
- HP and hunger/thirst are restored to full for the Chamber respawn.
- The permanent layer is not modified.

The scene then transitions to the Chamber. A death summary overlay displays what was lost (weapons, ammo counts, item counts) before the transition completes.

### Version and Migration

`SAVE_VERSION = 2`. Legacy upgrade key names (`stash_size`, `max_health`, `ammo_capacity`) are migrated to the canonical six-category names via `migrate_chamber_upgrades`. The knife is always guaranteed in the permanent stash; if missing from a loaded save, it is inserted at position 0.

---

## 13. Future Features

The following improvements are planned or under consideration for future development iterations.

### Weather System

Dynamic weather with gameplay impact: rain that reduces visibility and muffles sound (masking infected footsteps), fog that shrinks the effective detection radius on both sides, and heat events that accelerate thirst drain. Weather states would be seeded by the in-game time cycle.

### Factions and Human Survivors

NPC survivor groups with distinct behaviors: hostile raiders who patrol fixed routes and attack on sight, neutral scavengers who trade or flee, and a friendly enclave that offers quests and a secondary safe zone. Faction reputation would be a persistent variable.

### Traders and Bartering

A roaming merchant NPC appearing on the map at semi-random intervals. The player could trade scrap, food, and materials for ammunition, weapon parts, or temporary consumables. The trader's inventory and prices would shift based on the in-game day count.

### Quest System

Structured optional objectives: retrieve specific items from named locations, clear a building of infected, escort supplies to a map marker. Quests would generate through a template system driven by the world seed and current progression state, and reward unique items or permanent upgrade materials not obtainable through normal looting.

### Procedural Dungeons

Multi-room underground structures accessible through surface entrances. Dungeons would feature higher enemy density, environmental hazards (darkness, collapsed passages), and concentrated rare loot. Completion of a dungeon would lock the entrance until the respawn timer expires.

### Special Infected

New enemy archetypes beyond the three base variants: a Screamer that alerts all infected within a wide radius when the player enters its detect range; a Bloater with an area-effect acid burst on death; a Runner that ignores obstacle steering and moves at extreme speed for short distances.

### Dynamic Events

Time-triggered world events that alter the surface for a limited duration: infected migration swarms moving across the map from a fixed origin, helicopter crash sites with dense military loot but immediate nearby threat escalation, alarm traps in buildings that trigger large local spawn waves.

### Audio Expansion

Locational sound with distance falloff for infected. Distinct footstep sounds per floor type (grass, concrete, cracked). Radio broadcasts from the Chamber providing lore fragments and hints about supply zone locations. Reactive ambient audio (infected wail layers increasing with nearby threat level).

### UI and Quality of Life

A pause menu with settings (volume sliders, key rebinding, display options). A tutorial overlay on the first expedition. An in-game codex that fills in lore fragments as the player explores named locations. A run summary screen after each expedition showing distance traveled, enemies killed, and loot value extracted.

---

*This document reflects the current development build. All systems described are implemented unless explicitly noted as future features.*
