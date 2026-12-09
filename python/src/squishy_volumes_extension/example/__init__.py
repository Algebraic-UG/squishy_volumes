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

import bpy

from .benchmark import EXAMPLE_BENCHMARK, setup_example_benchmark
from .boing_block import EXAMPLE_BOING_BLOCK, setup_example_boing_block
from .density import EXAMPLE_DENSITY, setup_example_density
from .multi_material import EXAMPLE_MULTI_MATERIAL, setup_example_multi_material
from .poissons_ratio import EXAMPLE_POISSONS_RATIO, setup_example_poissons_ratio
from .pull_apart import EXAMPLE_PULL_APART, setup_example_pull_apart
from .youngs_modulus import EXAMPLE_YOUNGS_MODULUS, setup_example_youngs_modulus

PARAMETER_KEYWORDS = {
    EXAMPLE_YOUNGS_MODULUS: "youngs_modulus",
    EXAMPLE_POISSONS_RATIO: "poissons_ratio",
    EXAMPLE_DENSITY: "density",
}


def setup_example_simulation(context, choice, value=None):
    collection = bpy.data.collections.new(choice)
    context.scene.collection.children.link(collection)
    view_layer = context.view_layer
    view_layer.active_layer_collection = view_layer.layer_collection.children[
        collection.name
    ]
    return _setup_example(context, choice, value)


def _setup_example(context, choice, value):
    if choice == EXAMPLE_BOING_BLOCK:
        return setup_example_boing_block(context)
    if choice == EXAMPLE_BENCHMARK:
        return setup_example_benchmark(context)
    if choice == EXAMPLE_MULTI_MATERIAL:
        return setup_example_multi_material(context)
    if choice == EXAMPLE_PULL_APART:
        return setup_example_pull_apart(context)
    if choice == EXAMPLE_YOUNGS_MODULUS:
        return setup_example_youngs_modulus(context, value)
    if choice == EXAMPLE_POISSONS_RATIO:
        return setup_example_poissons_ratio(context, value)
    if choice == EXAMPLE_DENSITY:
        return setup_example_density(context, value)
    raise RuntimeError(f"Unknown example simulation: {choice}")
