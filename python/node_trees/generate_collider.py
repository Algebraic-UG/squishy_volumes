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

from typing import Any, ClassVar

from bpy.types import GeometryNodeTree
from nodebpy import TreeBuilder
from nodebpy import geometry as g
from nodebpy.builder import (
    CustomGeometryGroup,
    FloatSocket,
    GeometrySocket,
)

from ._shared import names
from ._shared.inputs import DRIVEN_BY_SIMULATION, parameter_socket
from ._shared.matrix import self_matrix

REJECTED_TRIANGLE_AREA = 5e-6
MIN_TRIANGLE_AREA = 2 * REJECTED_TRIANGLE_AREA


def world_face_area(geometry: GeometrySocket) -> FloatSocket:
    world = g.TransformGeometry(geometry, mode="Matrix", transform=self_matrix())
    return g.SampleIndex.face.float(world, g.FaceArea(), g.Index()).o.value


def remove_degenerate_triangles(
    geometry: GeometrySocket, simulation_scale: FloatSocket
) -> GeometrySocket:
    min_world_area = MIN_TRIANGLE_AREA * simulation_scale * simulation_scale
    degenerate = world_face_area(geometry) < min_world_area
    any_degenerate = (
        g.AttributeStatistic.face.float(geometry, attribute=degenerate).o.max > 0.0
    )
    warned = g.Warning.warning(
        any_degenerate,
        "Removed degenerate triangles that Squishy Volumes would reject",
    ).o.show
    return (
        g.DeleteGeometry.only_faces(geometry, degenerate & warned, domain="FACE")
        >> g.MergeByDistance()
    ).o.geometry


class GenerateCollider(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Generate Collider")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        geometry = tree.inputs.geometry()
        friction = parameter_socket(tree, names.parameters.FRICTION, subtype="FACTOR")
        remove_degenerate = tree.inputs.boolean(
            "Remove Degenerate Triangles",
            True,
            description="Delete triangles with (almost) no area and merge close "
            "vertices, since Squishy Volumes rejects degenerate triangles",
        )
        simulation_scale = tree.inputs.float(
            "Simulation Scale",
            1.0,
            min_value=0.001,
            description=DRIVEN_BY_SIMULATION,
        )

        triangulated = g.Triangulate(geometry).o.mesh
        (
            remove_degenerate.switch.geometry(
                triangulated,
                remove_degenerate_triangles(triangulated, simulation_scale),
            )
            >> g.StoreNamedAttribute.point.vector(
                name=names.inputs.COLLIDER_POSITION.name,
                value=g.Position().o.position.transform(self_matrix()),
            )
            >> g.StoreNamedAttribute.face.float(
                name=names.inputs.COLLIDER_FRICTION.name, value=friction
            )
            >> tree.outputs.geometry()
        )


ASSET = GenerateCollider
