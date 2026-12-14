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
from nodebpy.types import InputGeometry, InputInteger

from .._shared import names
from .template_data import Kind

CODE_SHIFT = 28


class PieceMergeIds(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Piece Merge IDs")

    def __init__(
        self,
        pieces: InputGeometry = ...,
        mesh: InputGeometry = None,
        kind: InputInteger = 0,
        corner: InputInteger = 0,
        third: InputInteger = 0,
    ):
        super().__init__(
            Pieces=pieces, Mesh=mesh, Kind=kind, Corner=corner, Third=third
        )

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Pieces")
        pieces = tree.inputs.geometry("Pieces")
        mesh = tree.inputs.geometry("Mesh")
        kind = tree.inputs.integer("Kind", 0, hide_value=True)
        corner = tree.inputs.integer("Corner", 0, hide_value=True)
        third = tree.inputs.integer("Third", 0, hide_value=True)

        with g.Frame("Original Vertex and Edge at the Template Corner or Side"):
            vertex = g.SampleIndex.face_corner.integer(
                mesh, g.VertexOfCorner(g.Index()).o.vertex_index, corner
            ).o.value
            edge = g.SampleIndex.face_corner.integer(
                mesh, g.EdgesOfCorner(g.Index()).o.next_edge_index, corner
            ).o.value
            edge_start = g.SampleIndex.edge.integer(
                mesh, g.EdgeVertices().o.vertex_index_1, edge
            ).o.value

        with g.Frame("Third Counted from the Edge's First Vertex"):
            slot = (edge_start == vertex).switch.integer(3 - third, third)
            side_id = edge | g.BitMath.shift(slot, shift=CODE_SHIFT).o.value

        with g.Frame("Merge ID and Selection Kept on the Pieces"):
            is_side = kind == int(Kind.SIDE)
            captured = g.CaptureAttribute.point(
                pieces,
                items={
                    "Merge ID": is_side.switch.integer(vertex, side_id),
                    "Mergeable": kind != int(Kind.INTERIOR),
                },
            )
            captured >> output
            captured.o.merge_id >> tree.outputs.integer("Merge ID")
            captured.o.mergeable >> tree.outputs.boolean("Mergeable")
