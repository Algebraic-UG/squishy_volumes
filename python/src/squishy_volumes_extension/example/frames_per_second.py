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

EXAMPLE_FRAMES_PER_SECOND = "Frames per Second"
FRAMES = 100
CAPTURED_FRAMES = 48


def setup_example_frames_per_second(context: bpy.types.Context, frames_per_second: int):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_FRAMES_PER_SECOND, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = 0.2
    sim_props.frames_per_second = frames_per_second
    sim_props.bake_frames = FRAMES

    bpy.ops.mesh.primitive_monkey_add(
        location=(0, 0, 0), rotation=(math.radians(-45), 0, 0)
    )
    suzanne = context.active_object
    sv.add_input(sim_obj, suzanne, sv.PARTICLES)
    output_obj = sv.add_output(sim_obj, suzanne)
    for attribute in suzanne.squishy_volumes.alembic_attributes:
        if attribute.name in ("Initial Size", "Position Gradient"):
            attribute.enabled = True
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Deformed Cubes")

    bpy.ops.mesh.primitive_plane_add(location=(0, 0, -0.6))
    sv.add_input(sim_obj, context.active_object, sv.COLLIDER)

    bpy.ops.mesh.primitive_ico_sphere_add(scale=(0.5, 0.5, 0.5))
    sphere = context.active_object
    sphere.location = (3, 0, 0)
    sphere.keyframe_insert("location", frame=1)
    sphere.location = (-3, 0, 0)
    sphere.keyframe_insert("location", frame=CAPTURED_FRAMES)
    sv.add_input(sim_obj, sphere, sv.COLLIDER)

    sv.set_capture_range(sim_obj, 1, CAPTURED_FRAMES, scene=context.scene)

    stage_example(
        sim_obj,
        camera_location=(0.0, -11.0, 3.0),
        camera_target=(0.0, 0.0, -0.3),
    )
    return sim_obj
