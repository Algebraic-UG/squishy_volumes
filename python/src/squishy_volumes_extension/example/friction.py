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
from mathutils import Matrix, Vector

from .staging import stage_example

EXAMPLE_FRICTION = "Friction"
SLOPE_ANGLE = math.radians(20)


def setup_example_friction(context: bpy.types.Context, friction: float):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_FRICTION, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = 0.2
    sim_props.bake_frames = 100

    slope = Matrix.Rotation(SLOPE_ANGLE, 3, "X")
    bpy.ops.mesh.primitive_cube_add(
        size=2,
        scale=Vector((1.0, 1.0, 0.5)),
        location=slope @ Vector((0.0, -1.0, 1.5)),
    )
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    cube = context.active_object
    sv.add_input(sim_obj, cube, sv.PARTICLES)
    output_obj = sv.add_output(sim_obj, cube)
    generator = cube.modifiers["Squishy Volumes Input"]
    sv.set_modifier_input(generator, "Young's Modulus", 0.1)
    sv.set_modifier_input(generator, "Random", 0.0)
    sv.set_modifier_input(generator, "Velocity", True)
    sv.set_modifier_input(generator, "Velocity Linear", (0.0, 5.0, 0.0))
    for attribute in cube.squishy_volumes.alembic_attributes:
        if attribute.name in ("Initial Size", "Position Gradient"):
            attribute.enabled = True
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Deformed Cubes")

    bpy.ops.mesh.primitive_plane_add(size=12, rotation=(SLOPE_ANGLE, 0, 0))
    plane = context.active_object
    sv.add_input(sim_obj, plane, sv.COLLIDER)
    sv.set_modifier_input(
        plane.modifiers["Squishy Volumes Input"], "Friction", friction
    )

    stage_example(
        sim_obj,
        camera_location=(13.0, -4.0, 3.0),
        camera_target=(0.0, -1.0, 0.0),
    )
    return sim_obj
