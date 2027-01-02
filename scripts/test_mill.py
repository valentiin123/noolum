"""The mill holds together: one shaft from the wheel to the gearing, gears that
mesh, and the constants of Scene.metal equal to the art's."""

import math
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "art" / "village"), str(ROOT / "scripts")]

import numpy as np

import build
import interiors as mill
from mesh import rot_y

SHADER = (ROOT / "engine" / "Shaders" / "Scene.metal").read_text()


def constant(name):
    body = re.search(name + r"[^=]*=\s*(.*?);", SHADER, re.S).group(1)
    return [float(v) for v in re.findall(r"(?<![\w.])-?\d+\.\d+", body)]


class Mill(unittest.TestCase):
    def setUp(self):
        _, x, y, z, yaw = next(p for p in build.PLACES if p[0] == "h_mill")
        q = rot_y(yaw) @ [mill.PIT[0], 0, mill.WHEEL_Z]
        self.wheel = (x + q[0], y + mill.PIT[1], z + q[2])

    def test_paddles_dip_without_touching_the_bed(self):
        low = self.wheel[1] - (0.95 + 0.13)
        self.assertGreater(low, float(build.height(self.wheel[0], self.wheel[2])))
        self.assertLess(low, build.WATER_Y - 0.2)

    def test_wheel_is_in_the_stream(self):
        self.assertLess(float(build.stream_distance(self.wheel[0], self.wheel[2])), 0.0)

    def test_shader_pivots_rates_and_foam(self):
        pivots = constant("SPIN_PIVOT")[-8:]  # parts 2 to 5
        want = [*mill.PIT[:2], mill.UPRIGHT[0], mill.UPRIGHT[1] + mill.SHIFT_Z,
                mill.STONES[0], mill.STONES[1] + mill.SHIFT_Z, 0.0, 0.0]
        np.testing.assert_allclose(pivots, want, atol=1e-5)
        rate = constant("SPIN_RATE")
        upright = rate[1] * mill.PIT_TEETH / mill.LANTERN_TEETH
        np.testing.assert_allclose(rate[1:], [rate[1], rate[1], upright, -upright * mill.SPUR_TEETH / mill.NUT_TEETH, 0.35],
                                   atol=1e-5)
        # the shader compares it with world positions: the core places the village at ORIGIN
        core = (ROOT / "core" / "src" / "village.rs").read_text()
        origin = [float(v) for v in re.search(r"const ORIGIN[^=]*= \((.*?), (.*?)\);", core).groups()]
        np.testing.assert_allclose(constant("WHEEL_AT"), [self.wheel[0] + origin[0], self.wheel[2] + origin[1]], atol=0.02)

    def test_windmill_sails_clear_the_tower_and_the_ground(self):
        hub = build.HUB
        self.assertGreater(hub[2] - 0.05, 1.55)                  # the widest of the cap
        self.assertGreater(hub[1] - math.hypot(0.95, 4.2), 0.5)  # the far corner of a sail

    def test_spur_wheel_clears_the_stair_rail(self):
        spur = math.dist(mill.UPRIGHT, mill.STONES) / (1 + mill.NUT_TEETH / mill.SPUR_TEETH)
        self.assertGreater(mill.UPRIGHT[1] + mill.SHIFT_Z - spur - 0.01, -0.72)  # the rail of the mill stair


if __name__ == "__main__":
    unittest.main()
