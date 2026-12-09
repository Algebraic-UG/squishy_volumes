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

EXAMPLE_POISSONS_RATIO = "Poisson's Ratio"
POISSONS_RATIO_DEFAULT = 0.3
SQUEEZED_FRAME = 48
STRETCHED_FRAME = 96
BAKE_FRAMES = 100


def setup_example_poissons_ratio(context: bpy.types.Context, poissons_ratio: float):
    import squishy_volumes as sv

    sim_obj = sv.add_simulation(EXAMPLE_POISSONS_RATIO, scene=context.scene)
    sim_props = sim_obj.squishy_volumes

    sim_props.grid_node_size = 0.2
    sim_props.gravity = (0.0, 0.0, 0.0)
    sim_props.bake_frames = BAKE_FRAMES

    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
    cube = context.active_object
    output_obj = sv.add_input(sim_obj, cube, sv.PARTICLES)
    generator = cube.modifiers["Squishy Volumes Input"]
    sv.set_modifier_input(generator, "Poisson's Ratio", poissons_ratio)
    sv.set_modifier_input(generator, "Random", 0.0)
    sv.set_modifier_input(generator, "Sampling Factor", 4.0)
    for attribute in cube.squishy_volumes.alembic_attributes:
        if attribute.name in ("Initial Size", "Position Gradient"):
            attribute.enabled = True
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    sv.set_modifier_input(visualization, "Display As", "Deformed Cubes")

    stage_example(
        context.scene,
        sim_obj,
        camera_location=(0.0, -12.0, 0.0),
        camera_target=(0.0, 0.0, 0.0),
    )

    for side in (1.0, -1.0):
        bpy.ops.mesh.primitive_cube_add(size=2, location=(0.9 * side, 0, 0))
        chooser = context.active_object
        chooser.scale = (0.1, 1.0, 1.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        chooser.display_type = "WIRE"
        chooser.hide_render = True
        for collection in list(chooser.users_collection):
            collection.objects.unlink(chooser)
        for collection in cube.users_collection:
            collection.objects.link(chooser)
        _choose, move = sv.add_goals(cube, choose=chooser)
        move.keyframe_insert("location", index=0, frame=1)
        for frame, x in ((SQUEEZED_FRAME, 0.45 * side), (STRETCHED_FRAME, side)):
            move.location.x = x - chooser.location.x
            move.keyframe_insert("location", index=0, frame=frame)
    sv.set_capture_range(sim_obj, 1, BAKE_FRAMES, scene=context.scene)
    return sim_obj
