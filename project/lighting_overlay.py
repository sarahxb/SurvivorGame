"""Compatibility shim: survival lighting lives in lighting_system (pygame-ce)."""

from lighting_system import LightingOverlay, LightingSystem

__all__ = ["LightingOverlay", "LightingSystem"]
