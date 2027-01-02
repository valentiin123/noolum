#!/usr/bin/env python3
"""Only petals and hearts use the petal cell of the atlas: stems and leaves do not."""
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "art/village"))
import flora


class Mesh:
    def __init__(self):
        self.uv = []

    def add(self, pos, nrm, tan, uv, *rest):
        self.uv.append(np.asarray(uv))


mesh = Mesh()
flora.flower(mesh, random.Random(1), (0, 0.3, 0), 0.04, petals=5)
petals, hearts, stem = mesh.uv
assert (petals > 0.75).all() and (hearts > 0.75).all(), "petals are not told apart from leaves"
assert (stem == flora.SOLID).all()
mesh = Mesh()
flora.broad_leaves(mesh, random.Random(1), (0, 0, 0), 0.1)
assert (mesh.uv[0][:, 0] < 0.25).all()
print("flower uv: ok")
