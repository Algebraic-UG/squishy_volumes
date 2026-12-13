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

import math

import bpy

from .staging import stage_example

EXAMPLE_GRID_NODE_SIZE = "Grid Node Size"
FRAMES = 100


def setup_example_grid_node_size(context: bpy.types.Context, grid_node_size: float):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_GRID_NODE_SIZE, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = grid_node_size
    sim_props.gravity = (0.0, 0.0, 0.0)
    sim_props.bake_frames = FRAMES

    bpy.ops.mesh.primitive_torus_add(
        location=(0, 0, 0), rotation=(0, math.radians(90), 0)
    )
    add_particles(sim_obj, context.active_object)

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(-2, 0, 0))
    generator = add_particles(sim_obj, context.active_object)
    sv.set_modifier_input(generator, "Velocity", True)
    sv.set_modifier_input(generator, "Velocity Linear", (2.0, 0.0, 0.0))

    sv.set_capture_range(sim_obj, 1, FRAMES, scene=context.scene)

    stage_example(
        sim_obj,
        camera_location=(-5.0, -12.0, 4.0),
        camera_target=(1.5, 0.0, 0.0),
    )
    return sim_obj


def add_particles(sim_obj: bpy.types.Object, obj: bpy.types.Object):
    import squishy_volumes as sv

    sv.add_input(sim_obj, obj, sv.PARTICLES)
    sv.add_output(sim_obj, obj)
    generator = obj.modifiers["Squishy Volumes Input"]
    sv.set_modifier_input(generator, "Random", 0.0)
    for attribute in obj.squishy_volumes.alembic_attributes:
        if attribute.name == "Initial Size":
            attribute.enabled = True
    return generator
