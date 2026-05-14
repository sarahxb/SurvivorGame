# Documentație tehnică — Shooter top-down cu zombi (Pygame)

## 1. Scopul proiectului

Proiectul este un joc 2D perspectivă top-down: jucătorul se mișcă pe o hartă cu tile-uri, trage asupra unor inamici (zombi), evită coliziuni cu pereții și obiecte statice. Nu se folosește un motor de joc complet; logica este implementată direct în Python cu biblioteca **Pygame**.

---

## 2. Tehnologii și rolul lor

| Tehnologie | Rol |
|------------|-----|
| **Python 3** | Limbajul principal; logica jocului, structuri de date, orchestrare. |
| **Pygame (>= 2.5)** | Fereastră grafică, buclă de evenimente, desenare 2D, imagini (`Surface`), timp (`Clock`, delta time), intrări tastatură/mouse, mixer opțional pentru sunet. |
| **Fișiere audio opționale** | Formate acceptate de Pygame mixer (ex. WAV) în `assets/`; jocul funcționează și fără ele. |
| **Fișiere imagine opționale** | PNG în `assets/sprites/`; dacă lipsesc, grafica este generată procedural la pornire. |

Nu sunt folosite baze de date, servere sau framework-uri web. Dependența declarată este doar `pygame` (vezi `requirements.txt`).

---

## 3. Arhitectură și structura fișierelor

Arhitectura urmărește **separarea responsabilităților**: fiecare modul grupează un concept (jucător, inamic, hartă, particule etc.), iar `game.py` orchestrează inițializarea, bucla principală și interacțiunile dintre sisteme.

| Fișier | Responsabilitate |
|--------|------------------|
| `main.py` | Punct de intrare; apelează `game.main()`. |
| `game.py` | Inițializare Pygame, hartă, jucător, listă gloanțe/zombi, bucla update/draw, coliziuni gloanțe–zombi, contact zombi–jucător, spawn, valuri, UI, integrare lumină și țintire. |
| `player.py` | Clasa `Player`: mișcare WASD, unghi spre cursor, arme și muniție, recul vizual și kick la foc, desenare sprite. |
| `enemy.py` | Clasa `Enemy`, tipuri de zombi, stări (viu/moarte în curs/eliminat), AI mișcare, spawn în afara viewport-ului. |
| `bullet.py` | Clasa `Bullet`: viteză, daune, coliziune cu tile-uri solide, desen. |
| `map.py` | Hartă pe grid: straturi podea/pereți, obiecte statice, coliziuni, desenare cu atlas sau fallback. |
| `collision.py` | Funcții AABB: `move_and_slide` pe pereți, suprapunere dreptunghiuri. |
| `camera.py` | Poziția viewport-ului în coordonate lume, urmărire netezită a jucătorului, tremurături ecran. |
| `particles.py` | Sistem de particule (poziție, viteză, durată de viață); efecte pentru foc, sânge, urme gloanțe etc. |
| `weapons.py` | Definiții de arme (rată de foc, daune, spread, viteză glonț, alice). |
| `sprite_atlas.py` | Încărcare sau generare procedurală a tile-urilor, personajelor, obiectelor și glonțului. |
| `lighting_overlay.py` | Strat semi-transparent peste ecran; flash la împușcare prin reducerea temporară a întunericului (fără orb disc aditiv problematic). |
| `aiming.py` | Crosshair ecran, linie de țintă cu gradient, con de spread pentru pușcă. |

Directorul `assets/` conține resurse opționale (`sprites/`, sunete). Proiectul rulează fără conținut artistic extern complet.

---

## 4. Bucla principală de joc

În `game.py`, bucla tipică este:

1. **Evenimente** (închidere fereastră, taste pentru arme, Escape).
2. **Update** cu **delta time** (`dt`): mișcare jucător, zombi, gloanțe, particule, cameră, timeri de spawn și valuri, coliziuni.
3. **Desenare** într-o ordine fixă: fundal/hartă, sânge decal, entități, particule, strat lumină, elemente țintire, UI, crosshair.

Această separare (input → update → render) este standard pentru jocuri în timp real și permite extinderea fără a amesteca logica cu desenarea.

---

## 5. AI-ul zombilor

Comportamentul este implementat în `enemy.py`, clasa `Enemy`.

### Stări

- **ALIVE**: inamic activ, poate fi lovit, se mișcă, poate da daune la contact.
- **DYING**: animație de moarte pe durată fixă; nu mai este țintă pentru gloanțe noi în mod obișnuit.
- **DEAD**: eliminat din listă la următorul pas de curățare.

### Logica de mișcare

- Se calculează distanța față de jucător.
- Dacă distanța este sub **`DETECT_RANGE`**, vectorul dorit este spre centrul jucătorului (urmărire).
- Dacă este peste rază, zombiul intră în mod **wander**: alege periodic o țintă de plimbare; ținta este parțial îndreptată spre jucător și are componentă aleatoare, pentru a nu rămâne mereu în zone moarte ale hărții.
- Viteza efectivă depinde de **tipul de zombi** (lent, rapid, tank): valori diferite de viteză maximă și viață.

### Evitarea obstacolelor

Metoda `_steer_avoid` verifică dacă direcția înainte intersectează un tile solid (folosind `TileMap.is_solid_tile`). Dacă da, încearcă unghiuri alternative (offset în radiani) până găsește o direcție liberă. Mișcarea finală folosește **`move_and_slide`** din `collision.py` față de lista de dreptunghiuri solide (pereți + obiecte care blochează).

### Spawn

Funcția `spawn_position_outside_view` alege poziții în interiorul hărții dar în afara dreptunghiului curent al camerei, astfel încât inamicii să apară de la marginea ecranului, nu deasupra jucătorului.

---

## 6. Sprite-uri și grafică

### Sistemul `SpriteAtlas` (`sprite_atlas.py`)

La pornire, clasa încearcă să încarce fișiere din `assets/sprites/` cu nume convenționale (ex. `floor_0.png`, `wall_1.png`, `player_walk_0.png`, `z0_walk_0.png`, `bullet.png`, `crate.png`).

Dacă un fișier lipsește, se generează o **suprafață procedurală** echivalentă (desen cu `pygame.draw`: elipse, dreptunghiuri, linii, culori și variații pseudo-aleatoare). Astfel, codul și gameplay-ul sunt testabile fără pachet grafic extern.

### Hartă

- **Podea**: mai multe ID-uri de tile (ex. iarbă, beton, crăpat) mapate la suprafețe din atlas.
- **Pereți**: tile-uri distincte vizual; coliziune pe grid.
- **Obiecte** (`MapObject`): dreptunghi de coliziune opțională și cheie pentru sprite (ladă, mașină, barieră, resturi).

### Personaje

- **Jucător**: cadre de mers din atlas, rotație după unghiul vizual (inclusiv recul); umbră discretă sub picioare în `player.draw`.
- **Zombi**: cadre diferite pentru mers și pentru moarte, în funcție de tip; la lovitură se poate afișa un flash alb scurt (blend aditiv).

### Efecte vizuale

- **Particule** (`particles.py`): obiecte mici cu viață limitată pentru flash țeavă, fum, sânge, urme, tești de cartuș.
- **Lighting overlay**: nu mai folosește un disc luminos aditiv mare pe ecran; folosește un strat uniform reglabil și un puls scurt la împușcare.
- **Țintire** (`aiming.py`): linie subțire cu transparență variabilă spre cursor, crosshair, con transparent doar pentru pușcă (spread).

---

## 7. Coliziuni

Coliziunile relevante sunt **AABB** (axis-aligned bounding boxes):

- Jucător și zombi față de pereți și obiecte: `move_and_slide` pe axele X și Y.
- Glonț față de tile solid: eșantionare la centrul sau poziția glonțului în coordonate de grid.
- Glonț față de zombi: `rect.colliderect`.
- Contact zombi–jucător: suprapunere dreptunghiuri; daune la interval controlat (`CONTACT_COOLDOWN`).

---

## 8. Arme și proiectile

`weapons.py` definește arme cu parametri: rată de foc, daune, unghi de spread, viteză glonț, număr de alice (pușcă), recul. `game.py` instanțiază `Bullet` cu acești parametri la fiecare tragere. Muniția este un dicționar per ID armă pe `Player`.

---

## 9. Rulare

Din directorul `project`:

```text
python main.py
```

Se recomandă un mediu virtual Python cu `pip install -r requirements.txt`.

---

## 10. Limitări cunoscute (context tehnic)

- Nu există pathfinding pe graf complet; zombii nu garantează găsirea celui mai scurt drum în labirint complex.
- Sunetele sunt opționale; lipsa fișierelor nu oprește jocul.
- Performanța cu foarte mulți inamici simultani depinde de CPU și de numărul de particule active.

---

Acest document descrie starea intenționată a proiectului la momentul redactării; detaliile de implementare pot fi verificate direct în sursele Python menționate.
