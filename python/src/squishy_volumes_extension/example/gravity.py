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

from .palette import collider_material
from .staging import stage_example

EXAMPLE_GRAVITY = "Gravity"
FLIP_FRAME = 48
GRAVITY = 9.8
SEGMENTS = 32
HALF_HEIGHT = 3.2
RADIUS = 2.0
NECK_RADIUS = 0.4


def setup_example_gravity(
    context: bpy.types.Context,
    *,
    viewport_culling: bool = False,
    render_culling: bool = True,
):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_GRAVITY, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = 0.25
    sim_props.bake_frames = 100
    sim_props.gravity = (0.0, 0.0, -GRAVITY)
    sim_obj.keyframe_insert("squishy_volumes.gravity", frame=FLIP_FRAME - 1)
    sim_props.gravity = (0.0, 0.0, GRAVITY)
    sim_obj.keyframe_insert("squishy_volumes.gravity", frame=FLIP_FRAME)

    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0, 0, 2))
    fluid = context.active_object
    sv.add_input(sim_obj, fluid, sv.PARTICLES)
    output_obj = sv.add_output(sim_obj, fluid)
    sv.set_modifier_input(fluid.modifiers["Squishy Volumes Input"], "Type", "Fluid")
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Reconstructed")
    sv.set_modifier_input(visualization, "Radius Scale", 0.25)

    hourglass = add_hourglass(context.collection)
    sv.add_input(sim_obj, hourglass, sv.COLLIDER)
    sv.backface_culling(hourglass, color=collider_material(0).diffuse_color)
    sv.show_backface_culling(
        scene=context.scene if render_culling else None,
        space=context.space_data if viewport_culling else None,
    )

    sv.set_capture_range(sim_obj, 1, FLIP_FRAME, scene=context.scene)

    stage_example(
        sim_obj,
        camera_location=(0.0, -20.0, 2.0),
        camera_target=(0.0, 0.0, 0.0),
    )
    return sim_obj


def add_hourglass(collection: bpy.types.Collection) -> bpy.types.Object:
    rings = ((-HALF_HEIGHT, RADIUS), (0.0, NECK_RADIUS), (HALF_HEIGHT, RADIUS))
    vertices = [
        (
            radius * math.cos(2 * math.pi * segment / SEGMENTS),
            radius * math.sin(2 * math.pi * segment / SEGMENTS),
            height,
        )
        for height, radius in rings
        for segment in range(SEGMENTS)
    ]

    def index(ring: int, segment: int) -> int:
        return ring * SEGMENTS + segment % SEGMENTS

    inward_sides = [
        (
            index(ring, segment),
            index(ring + 1, segment),
            index(ring + 1, segment + 1),
            index(ring, segment + 1),
        )
        for ring in range(len(rings) - 1)
        for segment in range(SEGMENTS)
    ]
    inward_bottom = [index(0, segment) for segment in range(SEGMENTS)]
    inward_top = [index(len(rings) - 1, -segment) for segment in range(SEGMENTS)]

    mesh = bpy.data.meshes.new("Hourglass")
    mesh.from_pydata(vertices, [], [*inward_sides, inward_bottom, inward_top])
    hourglass = bpy.data.objects.new("Hourglass", mesh)
    collection.objects.link(hourglass)
    return hourglass
