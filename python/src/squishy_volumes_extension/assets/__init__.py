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

from pathlib import Path

import bpy

from ..bridge import build_info

ASSET_FILE_PATH = Path(__file__).parent / "assets.blend"


def _is_development_build() -> bool:
    return "hot_reload" in build_info()["wrapper"]["crate_info"]["enabled_features"]


def _versioned(name: str) -> str:
    return f"{name} ({build_info()['wrapper']['crate_info']['version']})"


def _link_tree(name: str) -> bpy.types.NodeTree:
    with bpy.data.libraries.load(str(ASSET_FILE_PATH), link=True) as (_src, dst):
        dst.node_groups = [name]
    return dst.node_groups[0]


def _append_tree(name: str) -> bpy.types.NodeTree:
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    with bpy.data.libraries.load(str(ASSET_FILE_PATH)) as (_src, dst):
        dst.node_groups = [name]
    return dst.node_groups[0]


def _load_tree(name: str) -> bpy.types.NodeTree:
    if _is_development_build():
        return _link_tree(_versioned(name))
    return _append_tree(_versioned(name))


def create_geometry_nodes_visualize_particles() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Visualize Particles")


def create_geometry_nodes_restrict_view() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Restrict View")


def create_geometry_nodes_skin() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Skin")


def create_geometry_nodes_breaking_skin() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Breaking Skin")


def create_geometry_nodes_backface_culling() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Backface Culling")


def create_geometry_nodes_generate_particles() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Generate Particles")


def create_geometry_nodes_generate_collider() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Generate Collider")


def create_geometry_nodes_generate_goal_positions() -> bpy.types.NodeTree:
    return _load_tree("Squishy Volumes Set Goals")


def schedule_asset_reload():
    if _is_development_build():
        bpy.app.timers.register(reload_assets, first_interval=0)


def reload_assets():
    asset_path = ASSET_FILE_PATH.resolve()
    for library in bpy.data.libraries:
        if Path(bpy.path.abspath(library.filepath)).resolve() == asset_path:
            break
    else:
        return
    library.reload()
    # Reloading keeps the modifiers' bakes keyed by the old simulation zone ids,
    # and Blender crashes evaluating a zone without a bake. Reassigning the group
    # refreshes the bakes.
    # See https://projects.blender.org/blender/blender/issues/168285
    for obj in bpy.data.objects:
        for modifier in obj.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is not None and group.library == library:
                modifier.node_group = group
