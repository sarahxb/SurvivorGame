"""
Main menu + scene routing: Chamber interior, open world, persistent saves.
"""

from __future__ import annotations

import os
import random
from typing import List

import pygame

from asset_manager import AssetManager
from chamber import ChamberScene
from save_system import SaveGame, default_new_save, delete_save, load_save, save_exists, write_save
from sprite_atlas import SpriteAtlas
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
        return SpriteAtlas(self.assets_dir, tile_size=32, assets=self.assets)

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
        while self.running:
            choice = self._menu_loop()
            if choice == "quit":
                self.running = False
                break
            if choice == "restart":
                delete_save(self.project_dir)
                self.save = self._load_or_create_save(fresh=True)
            elif choice == "new":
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
                        w = WorldScene(
                            self._screen_holder,
                            self.clock,
                            self.project_dir,
                            sg,
                            on_enter_chamber=go_chamber,
                            font=self.font,
                            font_small=self.font_small,
                            assets=self.assets,
                            toggle_fullscreen=self.toggle_fullscreen,
                        )
                        w.run()
                        if w.closed_to_menu:
                            break
                        sg = self.save
                    continue

                w = WorldScene(
                    self._screen_holder,
                    self.clock,
                    self.project_dir,
                    sg,
                    on_enter_chamber=go_chamber,
                    font=self.font,
                    font_small=self.font_small,
                    assets=self.assets,
                    toggle_fullscreen=self.toggle_fullscreen,
                )
                w.run()
                if w.closed_to_menu:
                    break
                sg = self.save

        pygame.quit()


def main() -> None:
    SceneManager().main_loop()


if __name__ == "__main__":
    main()
