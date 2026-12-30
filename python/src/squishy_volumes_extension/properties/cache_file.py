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

OUTPUT_SEQUENCE = "SEQUENCE"
OUTPUT_STILL = "STILL"


class Squishy_Volumes_Properties_Cache_File(bpy.types.PropertyGroup):
    kind: bpy.props.EnumProperty(
        items=[
            (OUTPUT_SEQUENCE, "Sequence", "Follows the scene frame"),
            (OUTPUT_STILL, "Still", "Shows a single frame"),
        ],
        name="Kind",
        default=OUTPUT_SEQUENCE,
        options=set(),
    )
    offset: bpy.props.IntProperty(
        name="Offset",
        description="Frames counted from the recorded capture start.",
        default=0,
        options=set(),
    )


class Squishy_Volumes_Output_Cache_File(bpy.types.PropertyGroup):
    cache_file: bpy.props.PointerProperty(type=bpy.types.CacheFile, options=set())


def get_output_cache_files(sim_obj: bpy.types.Object) -> list[bpy.types.CacheFile]:
    return [
        output.cache_file
        for output in sim_obj.squishy_volumes.output_cache_files
        if output.cache_file is not None
    ]


def release_unused_cache_files(sim_obj: bpy.types.Object):
    users = bpy.data.user_map(subset=get_output_cache_files(sim_obj))
    outputs = sim_obj.squishy_volumes.output_cache_files
    for index, output in reversed(list(enumerate(outputs))):
        if not users.get(output.cache_file, set()) - {sim_obj}:
            outputs.remove(index)
