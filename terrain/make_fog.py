"""Make the fog-of-war texture for the map (phase 3.2): public/fog.webp.

A cloud pattern stored in the alpha channel (the colour is plain white): the site uses it as a CSS mask, so the fog
takes its colour from the theme (map.css) and its density from here. Made from the same fractal noise as the terrain
(gen_island.fbm), with a fixed seed, so it rebuilds identically. The file is small and committed: the site needs it,
and it changes only when this script does.

Usage: uv run --project terrain terrain/make_fog.py
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from PIL import Image

from gen_island import fbm

log = logging.getLogger(__name__)

OUT = Path(__file__).resolve().parents[1] / "public" / "fog.webp"
SIZE_PX = 256  # stretched over each fog patch: the clouds are soft, so more pixels add only bytes (512 px = 40 KB)
SEED = 3
QUALITY = 60  # WebP quality: the clouds are soft, so artefacts do not show


def fog_alpha(size_px: int = SIZE_PX, seed: int = SEED) -> np.ndarray:
    """Cloud density, 0 (clear) to 255 (thick), as an alpha channel.

    Args:
        size_px: side of the square texture, px.
        seed: random seed (fixed: the same seed gives the same clouds).

    Returns:
        uint8 array (size_px, size_px).
    """
    rng = np.random.default_rng(seed)
    clouds = fbm((size_px, size_px), 4, 5, rng)  # 0-1; billows a quarter of the texture across
    # Contrast curve: mostly fog with thinner rifts, not a uniform grey. 0.25-0.85 of the noise maps to 35-100 %.
    density = 0.35 + 0.65 * np.clip((clouds - 0.25) / 0.6, 0, 1)
    return np.round(density * 255).astype(np.uint8)


def main() -> None:
    """Write public/fog.webp."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    alpha = fog_alpha()
    rgba = np.dstack([np.full_like(alpha, 255)] * 3 + [alpha])
    Image.fromarray(rgba, "RGBA").save(OUT, quality=QUALITY, method=6)
    log.info("wrote %s (%.1f KB)", OUT, OUT.stat().st_size / 1024)


if __name__ == "__main__":
    main()
