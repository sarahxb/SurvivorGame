# Direcții viitoare de dezvoltare

Lista de mai jos propune îmbunătățiri posibile pentru jocul top-down shooter cu zombi. Nu sunt obligatorii; pot fi alese în funcție de timp și obiective.

## Interfață și flux de joc

- **Meniu principal**: ecran de start cu titlu, butoane „Joacă”, „Opțiuni”, „Ieșire”.
- **Meniu pauză**: activat cu tasta dedicată (ex. `P` sau `Escape` contextual); oprește logica de update, păstrează desenul sau un fundal estompat.
- **Ecran Game Over / Victoria**: rezumat (timp supraviețuit, valuri, eliminări), buton „Reîncepe” sau „Meniu”.
- **Tutorial scurt**: overlay la primul joc (controale, schimb arme 1–2–3).

## Dificultate și progresie

- **Niveluri de dificultate** (Ușor / Normal / Greu): modifică `MAX_ENEMIES`, intervalul de spawn, viața zombilor, daunele de contact, cantitatea de muniție la start.
- **Scalare explicită pe val**: fișier de configurare sau dicționar central (`difficulty.py`) în loc de valori fixe în `game.py`.
- **Moduri opționale**: „Valuri finite” cu ecran de victorie, „Infinit” ca acum, „Noapte” cu vizibilitate redusă.

## Grafică și prezentare

- **Sprite-uri proprii**: înlocuirea treptată a artelor procedurale din `sprite_atlas.py` cu fișiere PNG în `assets/sprites/` (deja suportate prin nume de fișier).
- **Animații mai bogate**: mai multe cadre pentru mers / moarte, sprite sheet-uri unificate și citire cu `Rect` de cadre.
- **Tile-uri artistice**: hărți mai mari, variante de podea și pereți, tranziții între zone (iarbă, asfalt, interior).
- **Efecte post-procesare ușoare**: vignette statică, particule pentru ploaie sau ceață subțire (fără motor 3D).
- **UI îmbunătățit**: bare de viață, iconițe pentru armă, fonturi dedicate (TTF).

## Sunet și muzică

- **Muzică de fundal**: loop pentru meniu și pentru gameplay, volum reglabil.
- **Sunete lipsă**: împușcătură, lovitură, moarte zombi, reload (chiar dacă reload nu există încă), feedback UI.
- **Mixer Pygame**: grupuri de canale (efecte vs. muzică) pentru a evita tăierea sunetelor.

## Gameplay

- **Reload manual** sau magazine finite per armă, cu animație scurtă.
- **Arme noi** sau upgrade-uri (daune, spread) ridicate de pe hartă.
- **Obiective**: apără un punct, supraviețuiește X minute, distruge un „boss” zombi.
- **Loot**: cutii de muniție, vindecare, arme temporare.
- **Hărți multiple**: fișiere de date pentru grid (JSON / CSV) încărcate de `map.py`.

## AI și comportament

- **Variații de zombi**: comportamente speciale (sprint scurt, strigăt care atrage alții), fără a complica excesiv pathfinding-ul.
- **Pathfinding simplu** (ex. A* pe grid) pentru zombi care trebuie să ocolească labirinturi mari; cost computațional mai mare decât sliding-ul actual.

## Persistență și setări

- **Salvare setări**: volum, dificultate, rezoluție, în `json` sau `ini`.
- **High scores** sau statistici locale.

## Calitate și livrare

- **Teste automate minime**: verificări pe coliziuni sau pe generarea hărții (pytest), fără a rula fereastra Pygame în CI dacă nu e configurat.
- **Packaging**: script `pyinstaller` sau similar pentru un executabil Windows.
- **Licențe**: menționare pentru fonturi și sprite-uri dacă nu sunt originale.

---

Documentul este orientativ; prioritățile depind de scopul proiectului (portofoliu, jam, produs educațional).
