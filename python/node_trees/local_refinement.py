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
from nodebpy.builder import CustomGeometryGroup

from ._local_refinement.attributes import RefineAttributes
from ._local_refinement.fuse import JoinPieces, Weld
from ._local_refinement.mask import SplitMask
from ._local_refinement.merge_ids import PieceMergeIds
from ._local_refinement.pieces import Pieces
from ._shared import names


class LocalRefinement(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Mesh")
        mesh = tree.inputs.geometry("Mesh")
        selection = tree.inputs.boolean("Selection", True, hide_value=True)

        with g.Frame("Warn about Non-Quads"):
            corner_counts = g.AttributeStatistic.face.float(
                mesh, attribute=g.FaceNeighbors().o.vertex_count
            )
            g.Warning.warning(
                (corner_counts.o.min != 4) | (corner_counts.o.max != 4),
                "Local refinement expects a mesh of quads only",
            )

        pieces = Pieces(mesh, selection, SplitMask(selection))
        merge_ids = PieceMergeIds(
            pieces, mesh, pieces.o.kind, pieces.o.corner, pieces.o.third
        )
        attributed = RefineAttributes(
            merge_ids,
            mesh,
            pieces.o.first_corner,
            pieces.o.uw,
            pieces.o.source_face,
            pieces.o.side_edge,
            pieces.o.on_side,
        )
        joined = JoinPieces(
            mesh, selection, attributed, pieces.o.piece, pieces.o.source_face
        )
        (
            Weld(
                joined,
                merge_ids.o.merge_id,
                merge_ids.o.mergeable,
                joined.o.vertex_touches_marked,
                joined.o.edge_touches_marked,
            )
            >> output
        )


ASSET = LocalRefinement
