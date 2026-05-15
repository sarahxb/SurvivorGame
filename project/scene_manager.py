"""
Main menu + scene routing: Chamber interior, open world, persistent saves.
"""

from __future__ import annotations

import math
import os
import random
from typing import List, Tuple

import pygame

from asset_manager import AssetManager
from chamber import ChamberScene
from chamber_progression import workbench_tier_bonus_steps
from save_system import SaveGame, default_new_save, delete_save, load_save, save_exists, write_save
from sprite_atlas import SpriteAtlas
from world_runtime_cache import get_world_runtime, invalidate_world_cache
from world_scene import WorldScene, SCREEN_H, SCREEN_W, TITLE


class SceneManager:
    def __init__(self) -> None:
        self.project_dir = os.path.dirname(os.path.abspath(__file__))
        self.assets_dir = os.path.join(self.project_dir, "assets")
        pygame.init()
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        # Single-element list so scenes always draw to the current display surface
        # after F11 toggles fullscreen (set_mode returns a new Surface).
        self._screen_holder: List[pygame.Surface] = [
            pygame.display.set_mode((SCREEN_W, SCREEN_H))
        ]
        self._fullscreen = False
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 34)
        self.font_small = pygame.font.Font(None, 24)
        self.running = True
        self.save: SaveGame | None = None
        self.assets = AssetManager(self.assets_dir)
        self._atlas_cache: SpriteAtlas | None = None

    @property
    def screen(self) -> pygame.Surface:
        return self._screen_holder[0]

    def toggle_fullscreen(self) -> None:
        """Exclusive fullscreen at the same logical resolution (1280×720). F11 from menu / game."""
        want_fs = not self._fullscreen
        flags = pygame.FULLSCREEN if want_fs else 0
        try:
            self._screen_holder[0] = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
            self._fullscreen = want_fs
        except pygame.error:
            pass

    def _atlas(self) -> SpriteAtlas:
        if self._atlas_cache is None:
            self._atlas_cache = SpriteAtlas(self.assets_dir, tile_size=32, assets=self.assets)
        return self._atlas_cache

    def _draw_loading_overlay(self, message: str) -> None:
        self.screen.fill((8, 10, 14))
        label = self.font.render(message, True, (205, 210, 225))
        self.screen.blit(label, (SCREEN_W // 2 - label.get_width() // 2, SCREEN_H // 2 - 18))
        pygame.display.flip()
        pygame.event.pump()

    def _create_world_scene(self, sg: SaveGame, on_enter_chamber) -> WorldScene:
        self._draw_loading_overlay("Loading surface...")
        world_data = get_world_runtime(
            self._atlas(),
            int(sg.world_seed or 1),
            workbench_tier_bonus_steps(sg.chamber_upgrades),
        )
        return WorldScene(
            self._screen_holder,
            self.clock,
            self.project_dir,
            sg,
            on_enter_chamber=on_enter_chamber,
            font=self.font,
            font_small=self.font_small,
            assets=self.assets,
            toggle_fullscreen=self.toggle_fullscreen,
            world_data=world_data,
            atlas=self._atlas(),
        )

    # ------------------------------------------------------------------
    # Intro cutscene
    # ------------------------------------------------------------------

    _SLIDES: List[List[str]] = [
        [
            "2029.",
            "",
            "Nimeni nu știa cum a început.",
            "Un virus. O armă. Un accident de laborator.",
            "Nu mai contează.",
        ],
        [
            "În 58 de zile, civilizația s-a oprit.",
            "",
            "Rețelele electrice — oprite.",
            "Guvernele — tăcute.",
            "Orașele — pustii.",
        ],
        [
            "Cei infectați nu mai sunt oameni.",
            "Nu simt durere. Nu obosesc. Nu se opresc.",
            "",
            "Ei caută.",
            "Mereu.",
        ],
        [
            "Tu ai supraviețuit.",
            "Nu știi cum. Nu știi de ce.",
            "",
            "Ai găsit un adăpost subteran — îl numești Chamber.",
            "Are pereți groși, o ușă rezistentă,",
            "și câteva conserve rămase.",
        ],
        [
            "Proviziile se termină.",
            "",
            "Afară, printre ruine, există resurse.",
            "Există speranță.",
            "",
            "Există și ei.",
        ],
        [
            "Ieși. Cauți. Supraviețuiești.",
            "",
            "Sau nu.",
        ],
    ]

    def _cutscene_loop(self) -> bool:
        """Plays the intro cutscene. Returns False if user quit the window."""
        font_big = pygame.font.Font(None, 42)
        font_body = pygame.font.Font(None, 30)
        font_hint = pygame.font.Font(None, 24)

        CHARS_PER_SEC = 38.0
        SLIDE_FADE_DUR = 0.55

        slide_idx = 0
        char_pos: float = 0.0
        fade_alpha: float = 0.0
        fading_in = True
        fading_out = False
        fade_out_alpha: float = 255.0
        skip_typing = False
        clock = pygame.time.Clock()

        # Pre-join slide text for total char counting
        def _full_text(idx: int) -> str:
            return "\n".join(self._SLIDES[idx])

        while slide_idx < len(self._SLIDES):
            dt = clock.tick(60) / 1000.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return False
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE,):
                        return True  # skip entire cutscene
                    if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        full_len = len(_full_text(slide_idx))
                        if char_pos < full_len and not skip_typing:
                            skip_typing = True
                            char_pos = float(full_len)
                        else:
                            fading_out = True

            # Fade in
            if fading_in:
                fade_alpha = min(255.0, fade_alpha + 255.0 * dt / SLIDE_FADE_DUR)
                if fade_alpha >= 255.0:
                    fading_in = False

            # Advance typing
            if not fading_out and not skip_typing:
                char_pos += CHARS_PER_SEC * dt

            # Fade out
            if fading_out:
                fade_out_alpha = max(0.0, fade_out_alpha - 255.0 * dt / SLIDE_FADE_DUR)
                if fade_out_alpha <= 0.0:
                    slide_idx += 1
                    char_pos = 0.0
                    fade_alpha = 0.0
                    fade_out_alpha = 255.0
                    fading_in = True
                    fading_out = False
                    skip_typing = False
                    continue

            # Draw background
            self.screen.fill((6, 7, 10))

            # Subtle vignette
            cx, cy = SCREEN_W // 2, SCREEN_H // 2
            for r in range(6, 0, -1):
                a = 18 + r * 6
                vsurf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
                pygame.draw.ellipse(
                    vsurf, (0, 0, 0, a),
                    pygame.Rect(cx - SCREEN_W // 2 * r // 5, cy - SCREEN_H // 2 * r // 5,
                                SCREEN_W * r // 5, SCREEN_H * r // 5)
                )
                self.screen.blit(vsurf, (0, 0))

            lines = self._SLIDES[slide_idx]
            full = _full_text(slide_idx)
            visible_chars = int(char_pos)
            shown = full[:visible_chars]
            shown_lines = shown.split("\n")

            # Draw lines
            total_h = len(lines) * 36
            start_y = SCREEN_H // 2 - total_h // 2 - 20
            drawn_lines = 0
            chars_left = visible_chars
            for line_idx, line in enumerate(lines):
                line_len = len(line) + 1  # +1 for \n
                if chars_left <= 0:
                    break
                partial = line[:max(0, chars_left)]
                chars_left -= line_len

                if not line:
                    drawn_lines += 1
                    continue

                is_first = (line_idx == 0 and line)
                font = font_big if is_first else font_body
                color = (220, 210, 190) if is_first else (180, 185, 195)

                surf = font.render(partial, True, color)

                # Apply fade-in alpha
                alpha_surf = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
                alpha_surf.blit(surf, (0, 0))
                alpha_val = int(fade_alpha * (fade_out_alpha / 255.0))
                alpha_surf.set_alpha(alpha_val)

                tx = SCREEN_W // 2 - surf.get_width() // 2
                ty = start_y + drawn_lines * 36
                self.screen.blit(alpha_surf, (tx, ty))
                drawn_lines += 1

            # Hint text (only when typing is done)
            full_shown = (int(char_pos) >= len(full))
            if full_shown and not fading_out:
                pulse = int(140 + 80 * math.sin(pygame.time.get_ticks() / 500.0))
                hint_surf = font_hint.render("[ SPACE — continuă  ·  ESC — sari tot ]", True, (pulse, pulse - 20, pulse - 40))
                hint_surf.set_alpha(int(fade_out_alpha))
                self.screen.blit(hint_surf, (SCREEN_W // 2 - hint_surf.get_width() // 2, SCREEN_H - 60))

            # Slide counter dots
            dot_x = SCREEN_W // 2 - len(self._SLIDES) * 14 // 2
            for d in range(len(self._SLIDES)):
                col = (200, 180, 120) if d == slide_idx else (50, 55, 65)
                pygame.draw.circle(self.screen, col, (dot_x + d * 14, SCREEN_H - 28), 4)

            pygame.display.flip()

        return True

    def _menu_loop(self) -> str:
        """Returns 'resume' | 'new' | 'restart' | 'quit'."""
        pygame.mouse.set_visible(True)
        while True:
            self.clock.tick(60)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.KEYDOWN:
                    mods = pygame.key.get_mods()
                    if event.key == pygame.K_F11 or (
                        event.key == pygame.K_RETURN and (mods & pygame.KMOD_ALT)
                    ):
                        self.toggle_fullscreen()
                        continue
                    if event.key == pygame.K_1:
                        return "resume"
                    if event.key == pygame.K_2:
                        return "new"
                    if event.key == pygame.K_3:
                        return "restart"
                    if event.key == pygame.K_4 or event.key == pygame.K_ESCAPE:
                        return "quit"
            self.screen.fill((14, 16, 22))
            title = self.font.render("Survival / Extraction", True, (230, 235, 250))
            self.screen.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 120))
            lines = [
                "[1] Resume Game",
                "[2] New Game",
                "[3] Restart Save (delete save file)",
                "[4] or ESC — Quit",
            ]
            y = 220
            for line in lines:
                c = (190, 200, 220)
                if line.startswith("[1]") and not save_exists(self.project_dir):
                    c = (90, 95, 110)
                t = self.font_small.render(line, True, c)
                self.screen.blit(t, (SCREEN_W // 2 - t.get_width() // 2, y))
                y += 36
            hint = self.font_small.render(
                "F11 sau Alt+Enter = fullscreen · WASD · ușă (sud) = chamber · ESC",
                True,
                (130, 140, 160),
            )
            self.screen.blit(hint, (SCREEN_W // 2 - hint.get_width() // 2, SCREEN_H - 80))
            pygame.display.flip()

    def _load_or_create_save(self, fresh: bool) -> SaveGame:
        if fresh:
            seed = random.randint(1, 1_000_000_000)
            sg = default_new_save(seed)
            write_save(self.project_dir, sg)
            return sg
        loaded = load_save(self.project_dir)
        if loaded:
            return loaded
        seed = random.randint(1, 1_000_000_000)
        sg = default_new_save(seed)
        write_save(self.project_dir, sg)
        return sg

    def main_loop(self) -> None:
        if not self._cutscene_loop():
            self.running = False
            pygame.quit()
            return
        while self.running:
            choice = self._menu_loop()
            if choice == "quit":
                self.running = False
                break
            if choice == "restart":
                invalidate_world_cache()
                delete_save(self.project_dir)
                self.save = self._load_or_create_save(fresh=True)
            elif choice == "new":
                invalidate_world_cache()
                self.save = self._load_or_create_save(fresh=True)
            elif choice == "resume":
                if not save_exists(self.project_dir):
                    continue
                self.save = self._load_or_create_save(fresh=False)
            else:
                continue

            sg = self.save
            if sg is None:
                continue

            while self.running and sg is not None:

                def go_chamber(s: SaveGame) -> None:
                    self.save = s

                if sg.scene == "chamber":
                    atlas = self._atlas()

                    def go_world(s: SaveGame) -> None:
                        self.save = s

                    ch = ChamberScene(
                        self._screen_holder,
                        self.clock,
                        self.project_dir,
                        self.assets_dir,
                        atlas,
                        sg,
                        on_exit_to_world=go_world,
                        font=self.font,
                        font_small=self.font_small,
                        toggle_fullscreen=self.toggle_fullscreen,
                    )
                    ch.run()
                    if ch.closed_to_menu:
                        break
                    sg = self.save
                    # Run surface immediately after exit; avoids relying on a second while-iteration
                    # (which can fail to run in some environments / edge timing).
                    if sg is not None and sg.scene == "world":
                        w = self._create_world_scene(sg, go_chamber)
                        w.run()
                        if w.closed_to_menu:
                            break
                        sg = self.save
                    continue

                w = self._create_world_scene(sg, go_chamber)
                w.run()
                if w.closed_to_menu:
                    break
                sg = self.save

        pygame.quit()


def main() -> None:
    SceneManager().main_loop()


if __name__ == "__main__":
    main()
