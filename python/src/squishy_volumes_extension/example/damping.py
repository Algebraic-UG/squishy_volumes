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

from ..get_preferences import get_preferences
from .staging import stage_example

EXAMPLE_DAMPING = "Damping"


def setup_example_damping(context: bpy.types.Context, damping: float):
    import squishy_volumes as sv

    get_preferences().allow_scaled_input = True

    sim_obj = sv.add_simulation(EXAMPLE_DAMPING, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = 0.2
    sim_props.bake_frames = 100
    sim_props.gravity = (0.0, 0.0, 0.0)
    sim_props.damping = damping

    bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
    cube = context.active_object
    cube.scale = (1.0, 2.0, 1.0)
    sv.add_input(sim_obj, cube, sv.PARTICLES)
    output_obj = sv.add_output(sim_obj, cube)
    sv.set_modifier_input(cube.modifiers["Squishy Volumes Input"], "Random", 0.0)
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Points")
    sv.set_modifier_input(visualization, "Scale", 0.1)

    stage_example(
        sim_obj,
        camera_location=(7.0, -7.0, 3.0),
        camera_target=(0.0, 0.0, 0.0),
    )
    return sim_obj
