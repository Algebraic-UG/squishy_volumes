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
from bpy.app.handlers import persistent

from .get_preferences import debug_log
from .properties import follow_blend_file, get_simulation_objects
from .registration import add_handler, remove_handler


# Blender remaps the cache files' paths when saving to another folder, but not the
# simulations' directories, see
# https://github.com/Algebraic-UG/squishy_volumes/issues/621
@persistent
def follow_blend_file_location(*_):
    for sim_obj in get_simulation_objects():
        follow_blend_file(sim_obj.squishy_volumes)


def register_blend_file_handler():
    add_handler(bpy.app.handlers.save_post, follow_blend_file_location)
    add_handler(bpy.app.handlers.load_post, follow_blend_file_location)
    debug_log("blend file handler registered.")


def unregister_blend_file_handler():
    remove_handler(bpy.app.handlers.load_post, follow_blend_file_location)
    remove_handler(bpy.app.handlers.save_post, follow_blend_file_location)
    debug_log("blend file handler unregistered.")
