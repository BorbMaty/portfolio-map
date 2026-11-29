"""Tests for the fog texture: reproducible, and a cloud pattern rather than a flat veil."""

import numpy as np

from make_fog import fog_alpha


def test_fog_is_reproducible_and_cloudy():
    a = fog_alpha(size_px=128)
    assert a.shape == (128, 128) and a.dtype == np.uint8
    assert np.array_equal(a, fog_alpha(size_px=128))
    # Never fully clear (the floor is 35 %), but with real variation: thick billows and thinner rifts.
    assert a.min() >= round(0.35 * 255) - 1
    assert a.max() - a.min() > 100
