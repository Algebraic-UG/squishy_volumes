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


class Squishy_Volumes_Properties_Cache_File(bpy.types.PropertyGroup):
    uuid: bpy.props.StringProperty(
        name="UUID",
        description="The simulation whose frames this cache file loads.",
        default="",
        options=set(),
    )


def get_output_cache_files(uuid: str) -> list[bpy.types.CacheFile]:
    return [
        cache_file
        for cache_file in bpy.data.cache_files
        if uuid and cache_file.squishy_volumes.uuid == uuid
    ]
