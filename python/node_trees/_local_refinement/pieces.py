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

from bpy.types import GeometryNodeTree
from nodebpy import TreeBuilder
from nodebpy import geometry as g
from nodebpy.builder import CustomGeometryGroup
from nodebpy.types import InputBoolean, InputGeometry, InputInteger

from .._shared import names
from .template_data import Kind
from .templates import (
    CORNER,
    EDGE_SIDE,
    KIND,
    ON_SIDE,
    SIDE,
    TEMPLATE_PATTERN,
    THIRD,
    Templates,
)


class Pieces(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Pieces")

    def __init__(
        self,
        mesh: InputGeometry = ...,
        marked: InputBoolean = True,
        mask: InputInteger = 0,
    ):
        super().__init__(Mesh=mesh, Marked=marked, Mask=mask)

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Pieces")
        mesh = tree.inputs.geometry("Mesh")
        marked = tree.inputs.boolean("Marked", True, hide_value=True)
        mask = tree.inputs.integer("Mask", 0, hide_value=True)

        with g.Frame("One Point per Face, Carrying Its Index and First Corner"):
            face = g.Index().o.index
            first_corner = g.CornersOfFace(sort_index=0).o.corner_index
            per_face = g.CaptureAttribute.point(
                g.Points(g.DomainSize(mesh).o.face_count),
                items={
                    "Source Face": face,
                    "First Corner": g.SampleIndex.face.integer(
                        mesh, first_corner, face
                    ),
                },
            )

        with g.Frame("Template Picked by Mask on Each Marked Face"):
            pieces = g.RealizeInstances(
                g.InstanceOnPoints(
                    per_face,
                    selection=g.SampleIndex.face.boolean(mesh, marked, face),
                    instance=Templates(),
                    pick_instance=True,
                    instance_index=g.SampleIndex.face.integer(mesh, mask, face),
                )
            )

        with g.Frame("Template Point Data Kept Before Its Names Are Removed"):
            first = per_face.o.first_corner
            kind = g.NamedAttribute.integer(KIND).o.attribute
            is_corner = kind == int(Kind.CORNER)
            side_or_corner = is_corner.switch.integer(
                g.NamedAttribute.integer(SIDE).o.attribute,
                g.NamedAttribute.integer(CORNER).o.attribute,
            )
            points = g.CaptureAttribute.point(
                pieces,
                items={
                    "UW": g.Position().o.position,
                    "Kind": kind,
                    "Corner": first + side_or_corner,
                    "Third": g.NamedAttribute.integer(THIRD).o.attribute,
                    "Piece": True,
                },
            )

        with g.Frame("Template Edge Data: Original Edge Along Its Side"):
            first_at_edge = g.EvaluateAtIndex.point.integer(
                first, g.EdgeVertices().o.vertex_index_1
            ).o.value
            corner = first_at_edge + g.NamedAttribute.integer(EDGE_SIDE).o.attribute
            next_edge = g.EdgesOfCorner(g.Index()).o.next_edge_index
            edges = g.CaptureAttribute.edge(
                points,
                items={
                    "Side Edge": g.SampleIndex.face_corner.integer(
                        mesh, next_edge, corner
                    ),
                    "On Side": g.NamedAttribute.boolean(ON_SIDE).o.attribute,
                },
            )

        with g.Frame("Template Names Removed"):
            (
                g.RemoveNamedAttribute(
                    edges, pattern_mode="Wildcard", name=TEMPLATE_PATTERN
                )
                >> output
            )

        points.o.piece >> tree.outputs.boolean("Piece")
        per_face.o.source_face >> tree.outputs.integer("Source Face")
        first >> tree.outputs.integer("First Corner")
        points.o.uw >> tree.outputs.vector("UW")
        points.o.kind >> tree.outputs.integer("Kind")
        points.o.corner >> tree.outputs.integer("Corner")
        points.o.third >> tree.outputs.integer("Third")
        edges.o.side_edge >> tree.outputs.integer("Side Edge")
        edges.o.on_side >> tree.outputs.boolean("On Side")
