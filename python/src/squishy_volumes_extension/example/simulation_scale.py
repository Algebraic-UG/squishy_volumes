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

from .staging import stage_example

EXAMPLE_SIMULATION_SCALE = "Simulation Scale"
YOUNGS_MODULUS_MPA = 0.1
LARGEST_GEOMETRY_SCALE = 2.0


def setup_example_simulation_scale(
    context: bpy.types.Context, simulation_scale: float, *, geometric: bool = False
):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_SIMULATION_SCALE, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    geometry_scale = 1.0 / simulation_scale if geometric else 1.0
    sim_props.simulation_scale = 1.0 if geometric else simulation_scale
    sim_props.grid_node_size = 0.2 * geometry_scale

    bpy.ops.mesh.primitive_cube_add(size=2 * geometry_scale, location=(0, 0, 0))
    cube = context.active_object
    output_obj = sv.add_input(sim_obj, cube, sv.PARTICLES)
    generator = cube.modifiers["Squishy Volumes Input"]
    sv.set_modifier_input(generator, "Young's Modulus", YOUNGS_MODULUS_MPA)
    sv.set_modifier_input(generator, "Random", 0.0)
    for attribute in cube.squishy_volumes.alembic_attributes:
        if attribute.name in ("Initial Size", "Position Gradient"):
            attribute.enabled = True
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Deformed Cubes")

    bpy.ops.mesh.primitive_plane_add(
        size=10 * geometry_scale, location=(0, 0, -2 * geometry_scale)
    )
    sv.add_input(sim_obj, context.active_object, sv.COLLIDER)

    camera_scale = LARGEST_GEOMETRY_SCALE if geometric else 1.0
    stage_example(
        sim_obj,
        camera_location=(8.5 * camera_scale, -8.5 * camera_scale, camera_scale),
        camera_target=(0.0, 0.0, -0.7 * camera_scale),
    )
    return sim_obj
