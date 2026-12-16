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

from ..assets import (
    create_geometry_nodes_breaking_skin,
    create_geometry_nodes_generate_collider,
    create_geometry_nodes_generate_particles,
    create_geometry_nodes_visualize_particles,
)
from ..errors import InvalidInput
from ..properties import (
    INPUT_TYPE_COLLIDER,
    INPUT_TYPE_PARTICLES,
    PARTICLE_ATTRIBUTE_MAPPING,
    get_output_cache_files,
    get_simulation_objects,
)
from ..util import copy_simple_property_group
from .cache_files import output_cache_file
from .tools import (
    MODIFIER_PREFIX,
    add_modifier_drivers,
    require_editable,
    set_modifier_input,
    simulation_of,
)

PARTICLES = INPUT_TYPE_PARTICLES
COLLIDER = INPUT_TYPE_COLLIDER
GEOMETRY_NODES_TYPES = {
    "MESH",
    "CURVE",
    "FONT",
    "CURVES",
    "POINTCLOUD",
    "VOLUME",
    "GREASEPENCIL",
    "EMPTY",
}
GENERATORS = {
    PARTICLES: create_geometry_nodes_generate_particles,
    COLLIDER: create_geometry_nodes_generate_collider,
}


def input_problem(obj: bpy.types.Object) -> str | None:
    if obj.type != "MESH":
        return f"{obj.name} is not a mesh"
    if not obj.is_editable:
        return f"{obj.name} is linked from a library"
    return None


def is_input(obj: bpy.types.Object) -> bool:
    uuid = obj.squishy_volumes.uuid
    return any(
        sim_obj.squishy_volumes.uuid == uuid
        for sim_obj in get_simulation_objects()
        if uuid and sim_obj != obj
    )


def add_input(
    sim_obj: bpy.types.Object,
    obj: bpy.types.Object,
    input_type: str = PARTICLES,
    *,
    default_generation: bool = True,
) -> None:
    if input_type not in GENERATORS:
        raise InvalidInput(f"Unknown input type {input_type}")
    problem = input_problem(obj)
    if problem is not None:
        raise InvalidInput(problem)

    input_props = obj.squishy_volumes
    input_props.input_type = input_type
    input_props.add_default_generation = default_generation
    input_props.uuid = sim_obj.squishy_volumes.uuid

    if default_generation:
        _add_default_generation(sim_obj, obj)
    if input_type == PARTICLES:
        reset_alembic_attributes(obj)


def add_output(
    input_obj: bpy.types.Object,
    *,
    still: bool = False,
    offset: int = 0,
    default_visualization: bool = True,
) -> bpy.types.Object:
    sim_obj = simulation_of(input_obj)
    if input_obj.squishy_volumes.input_type != PARTICLES:
        raise InvalidInput(f"{input_obj.name} is not a particle input")

    cache_file = output_cache_file(sim_obj, still=still, offset=offset)
    output_obj = _add_output_object(cache_file, input_obj)
    if default_visualization:
        modifier = output_obj.modifiers.new("Squishy Volumes Output", type="NODES")
        modifier.node_group = create_geometry_nodes_visualize_particles()
    return output_obj


def add_skin(obj: bpy.types.Object, input_obj: bpy.types.Object) -> bpy.types.Modifier:
    if obj.type not in GEOMETRY_NODES_TYPES:
        raise InvalidInput(f"{obj.name} can't take a geometry nodes modifier")
    require_editable(obj)
    node_group = create_geometry_nodes_breaking_skin()
    sequence = add_output(input_obj, default_visualization=False)
    sequence.name = f"{input_obj.name} - Skin Sequence"
    reference = add_output(input_obj, still=True, default_visualization=False)
    reference.name = f"{input_obj.name} - Skin Reference"
    for output in (sequence, reference):
        output.hide_viewport = True
        output.hide_render = True

    modifier = obj.modifiers.new(f"{MODIFIER_PREFIX} Skin", "NODES")
    modifier.node_group = node_group
    set_modifier_input(modifier, "Sequence", sequence)
    set_modifier_input(modifier, "Reference", reference)
    return modifier


def remove_input(obj: bpy.types.Object):
    obj.squishy_volumes.uuid = ""


def output_objects(
    sim_obj: bpy.types.Object, input_obj: bpy.types.Object
) -> list[bpy.types.Object]:
    return [
        obj for obj in bpy.data.objects if output_modifiers(obj, sim_obj, input_obj)
    ]


def output_modifiers(
    obj: bpy.types.Object, sim_obj: bpy.types.Object, input_obj: bpy.types.Object
) -> list[bpy.types.Modifier]:
    return [
        modifier
        for modifier in obj.modifiers
        if modifier.type == "MESH_SEQUENCE_CACHE"
        and modifier.cache_file in get_output_cache_files(sim_obj.squishy_volumes.uuid)
        and modifier.object_path == _output_path(input_obj)
    ]


def load_output(
    modifier: bpy.types.Modifier,
    cache_file: bpy.types.CacheFile,
    input_obj: bpy.types.Object,
):
    modifier.cache_file = cache_file
    modifier.object_path = _output_path(input_obj)


def reset_alembic_attributes(obj: bpy.types.Object):
    alembic_attributes = obj.squishy_volumes.alembic_attributes
    alembic_attributes.clear()
    for attribute_name in PARTICLE_ATTRIBUTE_MAPPING:
        alembic_attributes.add().name = attribute_name


def copy_alembic_attributes(
    source: bpy.types.Object, targets: list[bpy.types.Object]
) -> list[bpy.types.Object]:
    input_type = source.squishy_volumes.input_type
    updated = [
        target
        for target in targets
        if target != source
        and target.is_editable
        and target.squishy_volumes.input_type == input_type
    ]
    for target in updated:
        target_attributes = target.squishy_volumes.alembic_attributes
        target_attributes.clear()
        for attribute in source.squishy_volumes.alembic_attributes:
            copy_simple_property_group(source=attribute, target=target_attributes.add())
    return updated


def _add_default_generation(sim_obj: bpy.types.Object, obj: bpy.types.Object):
    modifier = obj.modifiers.new("Squishy Volumes Input", type="NODES")
    modifier.node_group = GENERATORS[obj.squishy_volumes.input_type]()
    add_modifier_drivers(sim_obj, modifier)


def _add_output_object(
    cache_file: bpy.types.CacheFile, obj: bpy.types.Object
) -> bpy.types.Object:
    output_name = f"{obj.name} - Output"
    output_obj = bpy.data.objects.new(
        name=output_name, object_data=bpy.data.pointclouds.new(output_name)
    )
    output_obj.rotation_euler.x = math.radians(-90)
    for collection in obj.users_collection:
        collection.objects.link(output_obj)
    modifier = output_obj.modifiers.new(
        "Squishy Volumes Load Output", "MESH_SEQUENCE_CACHE"
    )
    load_output(modifier, cache_file, obj)
    return output_obj


def _output_path(input_obj: bpy.types.Object) -> str:
    return f"/{input_obj.name}"
