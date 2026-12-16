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
from nodebpy.types import InputInteger

from . import names


class CompatibleColliderBits(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Compatible Collider Bits")

    def __init__(self, a: InputInteger = 0, b: InputInteger = 0):
        super().__init__(A=a, B=b)

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        a = tree.inputs.integer("A")
        b = tree.inputs.integer("B")
        with g.Frame("Near the Same Collider"):
            both_near = a & b
        with g.Frame("On Different Sides"):
            different_sides = g.BitMath.shift(a ^ b, 16).o.value
        g.Compare.integer.equal(both_near & different_sides, 0).o.result >> (
            tree.outputs.boolean(
                "Compatible",
                description="Whether A and B lie on the same side of every collider both are near",
            )
        )
