# Documentație tehnică — Survival / Extraction (Pygame)

Acest document descrie **arhitectura și implementarea** jocului **curent** (flux Chamber ↔ lume deschisă, salvare JSON, loot, intro). **Povestea (storyline)** și ghidul pentru jucător (controale, stații, loop de joc în limbaj accesibil) se află în **`GAME_GUIDE.md`** — mențineți acel fișier sincronizat când modificați narativul sau UX-ul.

Prototipul vechi **arenă / valuri** (`game.py`, buclă fără Chamber) rămâne în depozit pentru referință; **`main.py` nu îl pornește**. Fluxul activ este `scene_manager`.

---

## 1. Bucla de joc la nivel de aplicație (game loop)

La pornire, **controlul** aparține exclusiv lui **`SceneManager.main_loop()`** din `scene_manager.py`. Secvența este:

1. **`_cutscene_loop()`**  
   - Afișează slide-uri de text (lista `_SLIDES` — narativ în română).  
   - Timp: avans progresiv al caracterelor (`CHARS_PER_SEC`), fade in/out per slide.  
   - Intrări: **ESC** închide întreg intro-ul (return `False` → aplicația iese); altfel la final return `True`. **SPACE** / **ENTER**: completează textul curent sau trece la slide-ul următor (fade out).  
   - Desen: fundal întunecat, vignette eliptică, text centrat cu alpha.

2. **Meniul principal** — `_menu_loop()`  
   - Citește evenimente Pygame; taste **1–4**, **ESC**, **F11** / **Alt+Enter** (`toggle_fullscreen`).  
   - Returnează un cod simbolic: `resume` | `new` | `restart` | `quit`.

3. **Încărcare / creare save** — `_load_or_create_save(fresh)`  
   - Persistă `SaveGame` prin `save_system` (`load_save`, `default_new_save`, `write_save`).

4. **Bucla de scenă** (cât timp `self.running` și există `SaveGame`):  
   - Dacă `sg.scene == "chamber"`: instanțiază **`ChamberScene`** cu `screen_holder`, `toggle_fullscreen`, callback `on_exit_to_world`. Rulează `ch.run()`.  
   - La ieșire, dacă `sg.scene == "world"` (trecere imediată după ușă), pornește **`WorldScene`** în același cadru (comentariu în cod: evită race pe un medii).  
   - Altfel, dacă scena inițială e deja `world`, creează direct **`WorldScene`**.  
   - `WorldScene` apelează `on_enter_chamber` când extragerea reușește; `ChamberScene` apelează `on_exit_to_world` când jucătorul iese pe suprafață.

5. **Oprire** — `pygame.quit()` la ieșire din `main_loop`.

**Bucla internă a unei scene** (Chamber sau World) respectă clasic **evenimente → update(dt) → draw()** pe `pygame.display` curent (suprafața din `self._screen_holder[0]`).

### Separarea stratului de date (`save_system.py`)

- **Permanent (Chamber)**: `chamber_weapon_stash`, `chamber_ammo_stash`, `chamber_stash`, `chamber_upgrades` — supraviețuiește morții pe suprafață.  
- **Run (expediție)**: `backpack`, `owned_weapon_ids`, `ammo`, poziții lume cât `scene == "world"` — șters / resetat la `apply_death_penalty`.  
- **Întoarcere vie**: `apply_safe_return` promovează armele purtate în stash permanent înainte de a seta `scene` la `chamber`.

---

## 2. Tehnologii

| Tehnologie | Rol |
|------------|-----|
| **Python 3** | Logică, structuri de date. |
| **Pygame** | Fereastră, evenimente, desen 2D, timp, mixer. |
| **JSON** | Serializare `SaveGame` pe disc. |

Dependențe: vezi `requirements.txt` (în mod tipic doar `pygame`).

---

## 3. Afișare și fullscreen

- **`SceneManager`** păstrează `self._screen_holder: List[pygame.Surface]` cu un singur element: suprafața returnată de `pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)`.  
- **`toggle_fullscreen()`** comută `pygame.FULLSCREEN` vs 0 pe aceeași rezoluție logică **1280×720**.  
- **`ChamberScene`** și **`WorldScene`** primesc **lista** (nu o copie a suprafeței): proprietatea `screen` citește mereu `holder[0]`, astfel după `set_mode` desenul rămâne valid.  
- Fonturi: `pygame.font.Font(None, …)` (implicit SysFont).

---

## 4. Chamber (`chamber.py`)

### Hartă

- **`build_chamber_interior`**: grid **44×22** tile-uri, pereți perimetru, ușă sud (gol în perete).  
- **`MapObject`**: props (crate, locker, shelf_unit, radio_set, medkit_station, barrier, debris) — coliziune opțională (`blocks`).  
- Desen fallback pentru chei noi în **`map.py`** (`MapObject.draw`) dacă atlasul nu are PNG.

### Stații și interacțiune

- Dreptunghiuri **`pygame.Rect`** în coordonate lume: pat, birou, supply, locker, radio, medical, workbench, ammo; plus `_exit_rect` / `_exit_trigger`.  
- **`_try_use_stations()`**: test `player.rect.inflate(…).colliderect(station)`; deschide tab terminal (`_open_terminal_at`) sau popup radio (`_station_popup`).  
- **`_draw_interaction_hints`**: **doar text** când jucătorul e aproape (`inflate(72,72)` vs stație) — **fără** dreptunghiuri colorate mari pe conturul întreg al zonei (hitbox vizual). Iconițele mici procedurale rămân în **`_draw_station_sprites`** (centrul fiecărei stații).

### Terminal

- Tab-uri: Loadout, Weapons, Items, Ammo, Upgrades — aceleași structuri de date ca înainte de refactorul vizual.  
- Logica tastelor: `_handle_terminal_key`, `_transfer_one`, `_try_upgrade`, etc.

### Audio ambient (opțional)

- La init: caută `assets/sounds/chamber_ambient.wav` / `.ogg`; `Sound.play(-1)` pe canal; **`_stop_ambient()`** la ieșire în lume, quit, meniu.

### Spawn sigur

- **`chamber_default_spawn_xy`**, **`chamber_spawn_from_surface`** — poziție în quartierul stâng; **`_apply_save_to_player`** verifică și coliziunea cu `_exit_trigger` pentru salvări vechi pe ușă.

---

## 5. Lumea deschisă (`world_scene.py`, `world_gen.py`)

- **Generare**: `generate_survival_world` — tile map chunk-based / cache (`ChunkTileCache`), `chamber_center`, `entrance_trigger`, mastă BFS **reachable** pentru plasarea loot-ului.  
- **Zombi**: `Enemy`, densitate și pericol legate de **`danger_from_chamber`** (`world_manager.py`).  
- **Moarte**: la `not player.alive`, o singură dată **`_death()`** — snapshot pierderi, `apply_death_penalty`, `write_save`, overlay temporar, apoi intrare Chamber.  
- **Extragere**: coliziune prelungită cu `entrance_trigger` + `_complete_enter_chamber` → `_persist`, `apply_safe_return`, poziție chamber din `chamber_spawn_from_surface`, `scene = chamber`.

---

## 6. Sistem loot (`loot_system.py`)

- **`ZoneAnchor`**: poziție, `kind`, `radius`, opțional `tier_boost` (lab).  
- **`build_zones_from_world`**: combină interioare clădiri, mașini, zone sintetice (military, hospital, police, lab, hidden).  
- **`tier_from_distance`**, **`bump_tier_with_workbench`**, **`roll_loot_item`** (inclusiv gate pentru `tech_module` pe distanță + tier).  
- **`LootRespawnQueue`**: serializare în save; la tick, **`tier_boost_for_zone_kind`** pentru lab.

---

## 7. Inventar și iteme (`inventory.py`, `loot_sprites.py`)

- **`ItemId`** + **`STACK_LIMITS`**.  
- Sprites procedurale + culori glow în `loot_sprites.py`; legare în `LootPickup.draw`.

---

## 8. UI (`ui_hud.py`)

- HUD supraviețuire: bare, text, minimap, legendă provizii (**L**).  
- Culori puncte minimap per `kind` (store, military, hospital, police, lab, hidden, car).

---

## 9. Prototip arena (`game.py`)

- Buclă clasică: arena mică, valuri, spawn zombi — **nu** este legată de `SceneManager`. Păstrat pentru teste / referință; documentați dacă îl reactivați din meniu.

---

## 10. Rulare

```bash
cd project
pip install -r requirements.txt
python main.py
```

---

## 11. Limitări și note

- Pathfinding zombi: euristică + slide pe grid — nu A* complet pe hărți uriașe (cost).  
- Rezoluție logică fixă 1280×720 în fullscreen (scalare la driver/GPU).  
- Storyline / copy intro: sursa de adevăr pentru jucător = **`GAME_GUIDE.md`** + constantele `_SLIDES` din `scene_manager.py`.

---

*Document tehnic aliniat cu build-ul Survival / Extraction; pentru lista de idei viitoare în română vezi și `VIITOR_IMPLEMENTARI.md`.*
