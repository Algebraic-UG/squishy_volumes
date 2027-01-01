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

from ..bridge import ADDON_VERSION, SimulationHandle, is_local
from ..cache_paths import simulation_input_exists
from .object_input import *
from .object_simulation import *


def add_fields_from(source_cls, prefix=""):
    def decorator(target_cls):
        source_annotations = getattr(source_cls, "__annotations__", {})
        new_annotations = {f"{prefix}{k}": v for k, v in source_annotations.items()}

        existing_annotations = getattr(target_cls, "__annotations__", {})

        if new_annotations.keys() & existing_annotations.keys():
            raise RuntimeError("Clobbering annotations")

        existing_annotations.update(new_annotations)
        target_cls.__annotations__ = existing_annotations

        for name in new_annotations:
            setattr(target_cls, name, None)

        return target_cls

    return decorator


# only one set of the fields is valid for use, depending on the is_simulation
@add_fields_from(Squishy_Volumes_Properties_Simulation)
@add_fields_from(Squishy_Volumes_Properties_Input)
@add_fields_from(Squishy_Volumes_Properties_Input_Options)
class Squishy_Volumes_Properties(bpy.types.PropertyGroup):
    version: bpy.props.StringProperty(
        name="Version",
        description="""The Squishy Volumes version this object was set up with.
Empty if it isn't used by Squishy Volumes.""",
        options=set(),
    )
    is_simulation: bpy.props.BoolProperty(
        name="Is Simulation",
        description="Whether this object is a Squishy Volumes simulation object.",
        default=False,
        options=set(),
    )


def store_version(obj: bpy.types.Object):
    obj.squishy_volumes.version = ADDON_VERSION


def get_input_objects(sim_obj: bpy.types.Object) -> list[bpy.types.Object]:
    return [
        obj for obj in bpy.data.objects if obj.squishy_volumes.simulation == sim_obj
    ]


def get_simulation_of_input(obj: bpy.types.Object) -> bpy.types.Object | None:
    sim_obj = obj.squishy_volumes.simulation
    if sim_obj is None or not is_usable_simulation(sim_obj):
        return None
    return sim_obj


def clear_references_to_deleted_simulations():
    for obj in bpy.data.objects:
        sim_obj = obj.squishy_volumes.simulation
        if sim_obj is not None and is_local(obj) and _is_deleted(sim_obj):
            obj.squishy_volumes.simulation = None


def _is_deleted(obj: bpy.types.Object) -> bool:
    return is_local(obj) and not obj.users_scene and not obj.users_collection


def unloaded_simulations(context):
    return [
        obj
        for obj in get_simulation_objects()
        if not SimulationHandle.exists(session_uid=obj.session_uid)
        and simulation_input_exists(obj.squishy_volumes.directory)
    ]
