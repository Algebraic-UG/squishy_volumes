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

from ..bridge import SimulationHandle
from ..get_preferences import debug_log
from ..registration import class_registration
from .cache_file import *
from .object import *
from .scene import *


def frame_to_load(props: Squishy_Volumes_Properties, frame: int) -> int | None:
    sim = SimulationHandle.get(session_uid=props.id_data.session_uid)
    if sim is None:
        return None

    frame = frame - sim.capture_start_frame()

    simulated_frames = sim.available_frames()
    if simulated_frames < 1:
        return None
    max_frame = min(props.bake_frames, simulated_frames - 1)

    # clamping is more practical than not loading anything
    frame = max(0, min(max_frame, frame))

    return frame


classes = [
    Squishy_Volumes_Properties_Cache_File,
    Squishy_Volumes_Output_Cache_File,
    Squishy_Volumes_Properties_Simulation,
    Squishy_Volumes_Properties_Scene,
    Squishy_Volumes_Alembic_Attribute,
    Squishy_Volumes_Properties_Input_Options,
    Squishy_Volumes_Properties_Input,
    Squishy_Volumes_Properties,
]

register_classes, unregister_classes = class_registration(classes)


def register_properties():
    register_classes()
    bpy.types.Object.squishy_volumes = bpy.props.PointerProperty(
        type=Squishy_Volumes_Properties
    )
    bpy.types.Scene.squishy_volumes = bpy.props.PointerProperty(
        type=Squishy_Volumes_Properties_Scene
    )
    bpy.types.CacheFile.squishy_volumes = bpy.props.PointerProperty(
        type=Squishy_Volumes_Properties_Cache_File
    )
    subscribe_to_selection()
    debug_log("properties registered.")


def unregister_properties():
    unsubscribe_from_selection()
    del bpy.types.CacheFile.squishy_volumes
    del bpy.types.Scene.squishy_volumes
    del bpy.types.Object.squishy_volumes
    unregister_classes()
    debug_log("properties unregistered.")
