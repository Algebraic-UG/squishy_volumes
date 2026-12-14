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
from .attributes import MATERIAL_INDEX, at_first_vertex


class JoinPieces(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Join Pieces")

    def __init__(
        self,
        mesh: InputGeometry = ...,
        marked: InputBoolean = True,
        pieces: InputGeometry = None,
        piece: InputBoolean = False,
        source_face: InputInteger = 0,
    ):
        super().__init__(
            Mesh=mesh,
            Marked=marked,
            Pieces=pieces,
            **{"Piece": piece, "Source Face": source_face},
        )

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Mesh")
        mesh = tree.inputs.geometry("Mesh")
        marked = tree.inputs.boolean("Marked", True, hide_value=True)
        pieces = tree.inputs.geometry("Pieces")
        piece = tree.inputs.boolean("Piece", False, hide_value=True)
        source_face = tree.inputs.integer("Source Face", 0, hide_value=True)

        with g.Frame("Vertices and Edges Touching a Marked Face"):
            touches_marked = g.EvaluateOnDomain.face.boolean(marked).o.value
            points = g.CaptureAttribute.point(
                mesh, items={"Touches Marked": touches_marked}
            )
            edges = g.CaptureAttribute.edge(
                points, items={"Touches Marked": touches_marked}
            )

        with g.Frame("Marked Faces Removed, Every Edge and Vertex Kept"):
            holes = g.DeleteGeometry(edges, marked, mode="ONLY_FACE", domain="FACE")
            joined = g.JoinGeometry([holes, pieces])

        with g.Frame("Material Index Read Again after the Join Remapped It"):
            material_index = g.NamedAttribute.integer(MATERIAL_INDEX)
            restored = g.StoreNamedAttribute.face.integer(
                joined,
                selection=piece,
                name=MATERIAL_INDEX,
                value=g.SampleIndex.face.integer(
                    mesh, material_index.o.attribute, at_first_vertex(source_face)
                ),
            )
            has_material_index = g.SampleIndex.face.boolean(
                mesh, material_index.o.exists, 0
            ).o.value
            g.Switch.geometry(has_material_index, joined, restored) >> output
            points.o.touches_marked >> tree.outputs.boolean("Vertex Touches Marked")
            edges.o.touches_marked >> tree.outputs.boolean("Edge Touches Marked")


class Weld(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Weld")

    def __init__(
        self,
        mesh: InputGeometry = ...,
        merge_id: InputInteger = 0,
        mergeable: InputBoolean = False,
        vertex_touches_marked: InputBoolean = False,
        edge_touches_marked: InputBoolean = False,
    ):
        super().__init__(
            Mesh=mesh,
            **{
                "Merge ID": merge_id,
                "Mergeable": mergeable,
                "Vertex Touches Marked": vertex_touches_marked,
                "Edge Touches Marked": edge_touches_marked,
            },
        )

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Mesh")
        mesh = tree.inputs.geometry("Mesh")
        merge_id = tree.inputs.integer("Merge ID", 0, hide_value=True)
        mergeable = tree.inputs.boolean("Mergeable", False, hide_value=True)
        vertex_touches = tree.inputs.boolean(
            "Vertex Touches Marked", False, hide_value=True
        )
        edge_touches = tree.inputs.boolean(
            "Edge Touches Marked", False, hide_value=True
        )

        with g.Frame("Pieces Welded to the Mesh and Each Other"):
            welded = g.MergePoints(
                mesh,
                selection=vertex_touches | mergeable,
                merge_id=mergeable.switch.integer(g.Index(), merge_id),
            )

        with g.Frame("Split Original Edges Removed, Loose User Edges Kept"):
            faceless = g.EdgeNeighbors().o.face_count == 0
            (
                g.DeleteGeometry(
                    welded, edge_touches & faceless, mode="EDGE_FACE", domain="EDGE"
                )
                >> output
            )
