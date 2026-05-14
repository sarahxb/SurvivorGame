"""
Survival HUD: bars, outlined text, minimap — rendering only.

The HUD also surfaces the "run loot" warning: any weapon / item the player
is carrying but has NOT yet stored in the Chamber is highlighted so the
player understands what is at risk if they die before getting home.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable, List, Optional, Tuple

import pygame

if TYPE_CHECKING:
    from camera import Camera


def draw_outlined_text(
    surface: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    pos: Tuple[int, int],
    color: Tuple[int, int, int] = (235, 240, 255),
    outline: Tuple[int, int, int] = (0, 0, 0),
) -> None:
    x, y = pos
    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
        surface.blit(font.render(text, True, outline), (x + ox, y + oy))
    surface.blit(font.render(text, True, color), (x, y))


def draw_bar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill01: float,
    fill_color: Tuple[int, int, int],
    bg: Tuple[int, int, int] = (28, 30, 38),
) -> None:
    pygame.draw.rect(surface, bg, rect, border_radius=4)
    pygame.draw.rect(surface, (12, 14, 18), rect, 2, border_radius=4)
    inner = rect.inflate(-6, -6)
    w = max(0, int(inner.width * max(0.0, min(1.0, fill01))))
    if w > 0:
        pygame.draw.rect(surface, fill_color, pygame.Rect(inner.x, inner.y, w, inner.height), border_radius=2)


def draw_minimap(
    surface: pygame.Surface,
    camera: "Camera",
    player_world: Tuple[float, float],
    chamber_world: Tuple[float, float],
    map_w: int,
    map_h: int,
    rect: pygame.Rect,
    entrance_rect_world: Optional[pygame.Rect] = None,
    *,
    loot_zone_hints: Optional[List[Tuple[float, float, str]]] = None,
) -> None:
    panel = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    panel.fill((8, 10, 14, 200))
    pygame.draw.rect(panel, (60, 68, 82), panel.get_rect(), 1, border_radius=4)
    px, py = player_world
    cx, cy = chamber_world
    scale_x = (rect.w - 8) / max(1, map_w)
    scale_y = (rect.h - 8) / max(1, map_h)

    def to_mini(wx: float, wy: float) -> Tuple[int, int]:
        return int(4 + wx * scale_x), int(4 + wy * scale_y)

    # Finite world bounds (inner frame = playable area)
    inner = pygame.Rect(4, 4, rect.w - 8, rect.h - 8)
    pygame.draw.rect(panel, (95, 105, 125), inner, 1, border_radius=2)

    mx, my = to_mini(px, py)
    hx, hy = to_mini(cx, cy)

    # Chamber door / entrance footprint (scaled), min visible size
    if entrance_rect_world is not None:
        er = entrance_rect_world
        x0, y0 = to_mini(float(er.left), float(er.top))
        x1, y1 = to_mini(float(er.right), float(er.bottom))
        rw = max(4, abs(x1 - x0))
        rh = max(4, abs(y1 - y0))
        rx = min(x0, x1)
        ry = min(y0, y1)
        pygame.draw.rect(panel, (70, 210, 255), pygame.Rect(rx, ry, rw, rh), 2, border_radius=2)

    # Chamber (safe) — center of door / hub
    pygame.draw.circle(panel, (255, 200, 90), (hx, hy), 5)
    pygame.draw.circle(panel, (60, 45, 20), (hx, hy), 5, 1)

    # Radio / scanner: supply zone pings (nearest anchors to player).
    if loot_zone_hints:
        for wx, wy, kind in loot_zone_hints:
            qx, qy = to_mini(wx, wy)
            if kind == "store":
                col = (120, 210, 255)
            elif kind == "military":
                col = (255, 120, 120)
            elif kind == "hidden":
                col = (200, 140, 255)
            elif kind == "car":
                col = (255, 200, 100)
            elif kind == "hospital":
                col = (90, 235, 175)
            elif kind == "police":
                col = (110, 155, 255)
            elif kind == "lab":
                col = (230, 110, 255)
            else:
                col = (160, 170, 190)
            pygame.draw.circle(panel, col, (qx, qy), 3)
            pygame.draw.circle(panel, (20, 22, 28), (qx, qy), 3, 1)

    # Player
    pygame.draw.circle(panel, (120, 220, 140), (mx, my), 4)
    pygame.draw.circle(panel, (255, 255, 255), (mx, my), 6, 1)
    surface.blit(panel, rect.topleft)


SUPPLY_LEGEND_ROWS_RO: List[Tuple[str, str]] = [
    ("food", "Mâncare — merge în rucsac; Q pe hartă"),
    ("water", "Apă — rucsac; R pe hartă"),
    ("medkit", "Trusă — rucsac; F pe hartă"),
    ("ammo_pistol", "Gloanțe pistol — rucsac; folosite cu arma pistol (tasta 1/2/3)"),
    ("ammo_shotgun", "Cartușe shotgun — rucsac; cu shotgun echipat"),
    ("ammo_smg", "Muniție SMG — rucsac"),
    ("ammo_rifle", "Muniție pușcă — rucsac"),
    ("ammo_sniper", "Muniție lunetă — rucsac"),
    ("weapon_parts", "Piese armă — crafting / valoare; rucsac"),
    ("battery", "Baterii — utilități, radio, zone tehnice"),
    ("scrap", "Fier vechi — materiale; cantități mai mari departe de adăpost"),
    ("tech_module", "Modul tech rar — aproape doar departe + zone lab/militare"),
    ("weapon_*", "Arme pe jos — culegi; muniție mică se încarcă direct"),
]


def draw_supply_legend_dropdown(
    surface: pygame.Surface,
    font_small: pygame.font.Font,
    *,
    screen_w: int,
    panel_w: int,
    top_y: int,
    expanded: bool,
) -> pygame.Rect:
    """
    Top-right aligned legend for world pickups. Toggle with L or click header.
    Returns the header bar rect (for hit-testing).
    """
    pad_x = 8
    x = screen_w - panel_w - pad_x
    header_h = 22
    header_text = "Legenda provizii [L] " + ("▲" if expanded else "▼")
    hdr = pygame.Rect(x, top_y, panel_w, header_h)

    bg_h = pygame.Surface((panel_w, header_h), pygame.SRCALPHA)
    bg_h.fill((18, 22, 32, 230))
    pygame.draw.rect(bg_h, (100, 120, 150), bg_h.get_rect(), 1, border_radius=4)
    surface.blit(bg_h, hdr.topleft)
    draw_outlined_text(surface, font_small, header_text, (hdr.x + 8, hdr.y + 3), color=(210, 220, 240))

    if not expanded:
        return hdr

    line_h = 17
    nrows = len(SUPPLY_LEGEND_ROWS_RO) + 1
    body_h = 8 + nrows * line_h
    body = pygame.Rect(x, hdr.bottom + 2, panel_w, body_h)
    surf = pygame.Surface((body.w, body.h), pygame.SRCALPHA)
    surf.fill((10, 12, 18, 235))
    pygame.draw.rect(surf, (70, 82, 100), surf.get_rect(), 1, border_radius=4)
    yy = 6
    for key, desc in SUPPLY_LEGEND_ROWS_RO:
        draw_outlined_text(
            surf,
            font_small,
            f"{key}: {desc}",
            (6, yy),
            color=(175, 185, 205),
        )
        yy += line_h
    draw_outlined_text(
        surf,
        font_small,
        "Ammo în rucsac nu schimbă cifra 'Ammo' sus decât pt. arma curentă.",
        (6, yy),
        color=(255, 210, 140),
    )
    surface.blit(surf, body.topleft)
    return hdr


def draw_survival_hud(
    surface: pygame.Surface,
    font: pygame.font.Font,
    font_small: pygame.font.Font,
    *,
    health: int,
    health_max: int,
    hunger: float,
    thirst: float,
    ammo: int,
    weapon_name: str,
    threat_pct: float,
    zombie_count: int,
    fps: float,
    screen_w: int,
    hint: str = "",
    current_is_run_loot: bool = False,
    run_loot_weapons: Optional[Iterable[str]] = None,
    run_loot_items: int = 0,
    backpack_supplies_summary: str = "",
) -> int:
    pad = 12
    x0 = pad
    y0 = pad
    bar_w, bar_h = 180, 14
    draw_bar(surface, pygame.Rect(x0, y0, bar_w, bar_h), health / max(1, health_max), (200, 70, 85))
    draw_outlined_text(surface, font_small, f"HP {health}", (x0 + bar_w + 10, y0 - 2))
    y0 += 24
    draw_bar(surface, pygame.Rect(x0, y0, bar_w, bar_h), hunger / 100.0, (190, 130, 70))
    draw_outlined_text(surface, font_small, f"Food {hunger:.0f}", (x0 + bar_w + 10, y0 - 2))
    y0 += 24
    draw_bar(surface, pygame.Rect(x0, y0, bar_w, bar_h), thirst / 100.0, (70, 130, 200))
    draw_outlined_text(surface, font_small, f"Water {thirst:.0f}", (x0 + bar_w + 10, y0 - 2))
    y0 += 28
    draw_outlined_text(surface, font_small, f"{weapon_name}  |  Muniție (arma selectată): {ammo}", (x0, y0))
    y0 += 22
    draw_outlined_text(surface, font_small, f"Threat {threat_pct:.0f}%  |  Zeds {zombie_count}", (x0, y0))
    y0 += 22
    draw_outlined_text(surface, font_small, f"FPS {fps:.0f}", (x0, y0))
    if hint:
        y0 += 24
        draw_outlined_text(surface, font_small, hint, (x0, y0), color=(180, 190, 210))

    # weapon panel top-right — paints red when the current weapon is run loot.
    weapon_panel_w = 248
    extra_h = 22 if backpack_supplies_summary else 0
    pr = pygame.Rect(screen_w - weapon_panel_w - 8, pad, weapon_panel_w, 60 + extra_h)
    p = pygame.Surface((pr.w, pr.h), pygame.SRCALPHA)
    if current_is_run_loot:
        p.fill((40, 12, 14, 220))
        pygame.draw.rect(p, (220, 80, 90), p.get_rect(), 2, border_radius=6)
    else:
        p.fill((12, 14, 22, 210))
        pygame.draw.rect(p, (70, 78, 95), p.get_rect(), 1, border_radius=6)
    surface.blit(p, pr.topleft)
    draw_outlined_text(
        surface,
        font,
        weapon_name,
        (pr.x + 10, pr.y + 6),
        color=((255, 210, 200) if current_is_run_loot else (220, 230, 250)),
    )
    if current_is_run_loot:
        draw_outlined_text(
            surface,
            font_small,
            "RUN LOOT — lost on death",
            (pr.x + 10, pr.y + 34),
            color=(255, 200, 200),
        )
    if backpack_supplies_summary:
        draw_outlined_text(
            surface,
            font_small,
            f"Rucsac: {backpack_supplies_summary}",
            (pr.x + 8, pr.bottom - 18),
            color=(160, 210, 255),
        )

    # Bottom-center "at risk" warning: number of weapons/items that would be
    # lost if the player died right now.
    run_weapons_list = list(run_loot_weapons or [])
    if run_weapons_list or run_loot_items > 0:
        line = (
            f"AT RISK: {len(run_weapons_list)} weapon(s), {run_loot_items} item(s) — "
            "return to Chamber to store"
        )
        t = font_small.render(line, True, (255, 210, 130))
        bg = pygame.Surface((t.get_width() + 16, t.get_height() + 6), pygame.SRCALPHA)
        bg.fill((30, 18, 8, 200))
        pygame.draw.rect(bg, (210, 150, 80), bg.get_rect(), 1, border_radius=4)
        bx = (screen_w - bg.get_width()) // 2
        by = pad
        surface.blit(bg, (bx, by + 0))
        surface.blit(t, (bx + 8, by + 3))
    return pr.bottom
