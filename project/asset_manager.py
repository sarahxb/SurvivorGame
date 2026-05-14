"""
Centralized asset preload + cache for pygame-ce.
All images use convert_alpha(); pixel-art scaling uses nearest-neighbor (transform.scale).
No file I/O during gameplay after preload.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

import pygame

# pygame-ce: prefer C-accelerated math where used by callers
Vector2 = pygame.math.Vector2

TILE = 32
IMAGE_EXTS = (".png", ".webp")
SOUND_EXTS = (".wav", ".ogg")


def _resolve_subdir(assets_root: str, name: str) -> str:
    """Match folder case-insensitively (e.g. Player vs player)."""
    target = name.lower()
    if not os.path.isdir(assets_root):
        return os.path.join(assets_root, name)
    for entry in os.listdir(assets_root):
        if entry.lower() == target:
            return os.path.join(assets_root, entry)
    return os.path.join(assets_root, name)


def _scale_pixel_art(src: pygame.Surface, size: Tuple[int, int]) -> pygame.Surface:
    if src.get_size() == size:
        return src
    return pygame.transform.scale(src, size)


class AssetManager:
    """
    Preloads textures and sounds from:
    assets/{player,enemies,tiles,objects,items,ui,particles,sounds}/
    Keys are posix-style paths relative to assets/, e.g. 'tiles/floor_0.png'.
    """

    SUBDIRS = ("player", "enemies", "tiles", "objects", "items", "ui", "particles", "sounds")

    def __init__(self, assets_root: str) -> None:
        self.assets_root = os.path.normpath(assets_root)
        self._images: Dict[str, pygame.Surface] = {}
        self._sounds: Dict[str, pygame.mixer.Sound] = {}
        self._sheets: Dict[str, List[pygame.Surface]] = {}
        self._preload_all()

    def _preload_all(self) -> None:
        for sub in self.SUBDIRS:
            base = _resolve_subdir(self.assets_root, sub)
            if not os.path.isdir(base):
                continue
            for root, _, files in os.walk(base):
                for fn in files:
                    low = fn.lower()
                    path = os.path.join(root, fn)
                    rel = os.path.relpath(path, self.assets_root).replace("\\", "/")
                    if low.endswith(IMAGE_EXTS):
                        surf = self._load_texture_disk(path)
                        if surf is not None:
                            self._images[rel] = surf
                            self._images[rel.lower()] = surf
                    elif low.endswith(SOUND_EXTS):
                        snd = self._load_sound_disk(path)
                        if snd is not None:
                            self._sounds[rel] = snd
                            self._sounds[rel.lower()] = snd

    @staticmethod
    def _load_texture_disk(path: str) -> Optional[pygame.Surface]:
        try:
            surf = pygame.image.load(path)
            return surf.convert_alpha()
        except (pygame.error, OSError, FileNotFoundError):
            return None

    @staticmethod
    def _load_sound_disk(path: str) -> Optional[pygame.mixer.Sound]:
        try:
            return pygame.mixer.Sound(path)
        except (pygame.error, OSError):
            return None

    def has_image(self, rel_path: str) -> bool:
        k = rel_path.replace("\\", "/")
        return k in self._images or k.lower() in self._images

    def image(self, rel_path: str) -> Optional[pygame.Surface]:
        """Shared cached surface; treat as read-only."""
        k = rel_path.replace("\\", "/")
        return self._images.get(k) or self._images.get(k.lower())

    def image_scaled(self, rel_path: str, size: Tuple[int, int]) -> Optional[pygame.Surface]:
        """Nearest-neighbor scaled copy cached under derived key."""
        k = rel_path.replace("\\", "/") + f"@{size[0]}x{size[1]}"
        if k in self._images:
            return self._images[k]
        src = self.image(rel_path)
        if src is None:
            return None
        out = _scale_pixel_art(src, size).convert_alpha()
        self._images[k] = out
        return out

    def sheet_strip_horizontal(
        self,
        rel_path: str,
        frame_width: int,
        frame_height: Optional[int] = None,
    ) -> Optional[List[pygame.Surface]]:
        """Slice a horizontal sprite sheet into frames (cached)."""
        key = f"{rel_path}|strip|{frame_width}x{frame_height or -1}"
        if key in self._sheets:
            return self._sheets[key]
        sheet = self.image(rel_path)
        if sheet is None:
            return None
        w, h = sheet.get_size()
        fh = frame_height or h
        frames: List[pygame.Surface] = []
        x = 0
        while x + frame_width <= w:
            rect = pygame.Rect(x, 0, frame_width, fh)
            sub = sheet.subsurface(rect).copy()
            frames.append(sub.convert_alpha())
            x += frame_width
        if not frames:
            return None
        self._sheets[key] = frames
        return frames

    def sound(self, rel_path: str) -> Optional[pygame.mixer.Sound]:
        k = rel_path.replace("\\", "/")
        return self._sounds.get(k) or self._sounds.get(k.lower())

    def register_procedural(self, key: str, surface: pygame.Surface) -> None:
        """Register runtime-generated art (e.g. atlas fallbacks) into the cache."""
        s = surface.convert_alpha() if surface.get_flags() & pygame.SRCALPHA else surface.convert()
        self._images[key] = s
