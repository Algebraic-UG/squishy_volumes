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
from nodebpy.types import InputBoolean

from .._shared import names


class SplitMask(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Split Mask")

    def __init__(self, marked: InputBoolean = True):
        super().__init__(Marked=marked)

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.integer("Mask")
        marked = tree.inputs.boolean("Marked", True, hide_value=True)

        with g.Frame("Edge Split Unless an Unmarked Face Lies Across"):
            unmarked_across = g.EvaluateOnDomain.face.boolean(~marked)
            split = ~unmarked_across.o.value

        with g.Frame("Split Sides as Bits, Side j from Corner j"):
            bits = []
            for j in range(4):
                corner = g.CornersOfFace(sort_index=j).o.corner_index
                side = g.EdgesOfCorner(corner).o.next_edge_index
                flag = g.EvaluateAtIndex.edge.integer(split, side).o.value
                bits.append(g.BitMath.shift(flag, shift=j).o.value)
            ((bits[0] | bits[1]) | (bits[2] | bits[3])) >> output
