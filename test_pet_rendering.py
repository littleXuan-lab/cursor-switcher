"""Pixel checks for the two standalone renderers, without opening a desktop window."""
import unittest

import numpy as np

from desktop_pet import live2d_rig as qingxue
from qianxiao_pet import live2d_rig as qianxiao


def reference_premul(rgba):
    result = rgba.copy()
    rgb = rgba[:, :, :3].astype(np.uint16)
    result[:, :, :3] = (rgb * rgba[:, :, 3:] + 127) // 255
    return result


class PetRenderingTest(unittest.TestCase):
    def test_alpha_rounding(self):
        # Exercise every possible (color channel, alpha) combination.
        rgba = np.empty((256, 256, 4), dtype=np.uint8)
        rgba[:, :, :3] = np.arange(256)[:, None, None]
        rgba[:, :, 3] = np.arange(256)
        for rig in (qingxue, qianxiao):
            np.testing.assert_array_equal(rig.to_premul_u8(rgba), reference_premul(rgba))

    def test_sparse_layer_in_clipped_destination(self):
        rng = np.random.default_rng(42)
        dst = reference_premul(rng.integers(256, size=(88, 105, 4), dtype=np.uint8))
        for size in (0, 1, 43):
            src = np.zeros((60, 67, 4), dtype=np.uint8)
            src[5:5+size, 10:10+size] = reference_premul(
                rng.integers(256, size=(size, size, 4), dtype=np.uint8)
            )
            expected = dst.copy()
            sub = expected[9:69, 8:75]
            inv = 255 - src[:, :, 3:].astype(np.uint16)
            sub[:] = np.minimum(255, src + (sub * inv + 127) // 255)
            for rig in (qingxue, qianxiao):
                actual = dst.copy()
                rig.premul_over_u8(actual[9:69, 8:75], src)
                np.testing.assert_array_equal(actual, expected)


if __name__ == "__main__":
    unittest.main()
