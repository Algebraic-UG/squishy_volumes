# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of the Squishy Volumes extension.
# Copyright (C) 2025-2026  Algebraic UG (haftungsbeschränkt)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from collections.abc import Callable
from typing import NamedTuple

import bpy

from ..generator_parameters import DENSITY, FRICTION, POISSONS_RATIO, YOUNGS_MODULUS
from .benchmark import EXAMPLE_BENCHMARK, setup_example_benchmark
from .boing_block import EXAMPLE_BOING_BLOCK, setup_example_boing_block
from .damping import EXAMPLE_DAMPING, setup_example_damping
from .density import EXAMPLE_DENSITY, setup_example_density
from .frames_per_second import (
    EXAMPLE_FRAMES_PER_SECOND,
    setup_example_frames_per_second,
)
from .friction import EXAMPLE_FRICTION, setup_example_friction
from .gravity import EXAMPLE_GRAVITY, setup_example_gravity
from .grid_node_size import EXAMPLE_GRID_NODE_SIZE, setup_example_grid_node_size
from .multi_material import EXAMPLE_MULTI_MATERIAL, setup_example_multi_material
from .poissons_ratio import EXAMPLE_POISSONS_RATIO, setup_example_poissons_ratio
from .pull_apart import EXAMPLE_PULL_APART, setup_example_pull_apart
from .simulation_scale import (
    EXAMPLE_SIMULATION_SCALE,
    setup_example_simulation_scale,
)
from .youngs_modulus import EXAMPLE_YOUNGS_MODULUS, setup_example_youngs_modulus


class Example(NamedTuple):
    name: str
    description: str
    setup: Callable
    parameter: str | None = None
    options: tuple[str, ...] = ()
    note: str | None = None


EXAMPLES = [
    Example(
        EXAMPLE_BOING_BLOCK,
        "Just a simple elastic cube falling.",
        setup_example_boing_block,
    ),
    Example(
        EXAMPLE_BENCHMARK,
        """This sets up a million particle scene to benchmark your hardware.
The UI will be blocked for a few seconds.""",
        setup_example_benchmark,
    ),
    Example(
        EXAMPLE_MULTI_MATERIAL,
        "An elastic cube and a fluid sphere falling onto a plane.",
        setup_example_multi_material,
    ),
    Example(
        EXAMPLE_PULL_APART,
        "Two goals pulling the halves of an elastic cube apart.",
        setup_example_pull_apart,
    ),
    Example(
        EXAMPLE_YOUNGS_MODULUS,
        "An elastic cube with the chosen stiffness falling onto a plane.",
        setup_example_youngs_modulus,
        YOUNGS_MODULUS.identifier,
    ),
    Example(
        EXAMPLE_POISSONS_RATIO,
        "An elastic cube with the chosen Poisson's ratio squeezed and stretched "
        "by two goals.",
        setup_example_poissons_ratio,
        POISSONS_RATIO.identifier,
    ),
    Example(
        EXAMPLE_DENSITY,
        "An elastic cube with the chosen density falling onto a plane.",
        setup_example_density,
        DENSITY.identifier,
    ),
    Example(
        EXAMPLE_FRICTION,
        "A soft cube with the chosen friction sliding up a tilted plane.",
        setup_example_friction,
        FRICTION.identifier,
    ),
    Example(
        EXAMPLE_GRID_NODE_SIZE,
        "A ball shot through a torus, which only fits with a fine enough grid.",
        setup_example_grid_node_size,
        "grid_node_size",
    ),
    Example(
        EXAMPLE_FRAMES_PER_SECOND,
        "A ball sweeping through Suzanne, slowed down or sped up by the chosen "
        "simulation frame rate.",
        setup_example_frames_per_second,
        "frames_per_second",
    ),
    Example(
        EXAMPLE_GRAVITY,
        "A fluid in a closed hourglass, sent back through the neck "
        "when the animated gravity flips.",
        setup_example_gravity,
        options=("viewport_culling", "render_culling"),
    ),
    Example(
        EXAMPLE_SIMULATION_SCALE,
        "An elastic cube falling onto a plane, behaving as if it were smaller or "
        "larger by the chosen simulation scale.",
        setup_example_simulation_scale,
        "simulation_scale",
        ("geometric",),
    ),
    Example(
        EXAMPLE_DAMPING,
        "A cube stretched by its object scale, springing back and oscillating "
        "until the chosen damping calms it down.",
        setup_example_damping,
        "damping",
        note='This enables the preference "Allow Scaled Input".',
    ),
]
EXAMPLES_BY_NAME = {example.name: example for example in EXAMPLES}


def setup_example_simulation(context, choice, value=None, **options):
    collection = bpy.data.collections.new(choice)
    context.scene.collection.children.link(collection)
    view_layer = context.view_layer
    view_layer.active_layer_collection = view_layer.layer_collection.children[
        collection.name
    ]
    return _setup_example(context, choice, value, options)


def _setup_example(context, choice, value, options):
    example = EXAMPLES_BY_NAME.get(choice)
    if example is None:
        raise RuntimeError(f"Unknown example simulation: {choice}")
    if example.parameter is None:
        return example.setup(context, **options)
    return example.setup(context, value, **options)
