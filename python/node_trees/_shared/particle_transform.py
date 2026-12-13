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
from nodebpy.types import InputGeometry

from . import names
from .attributes import vector_attribute
from .matrix import matrix_from_columns


class ParticleTransform(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Particle Transform")

    def __init__(self, geometry: InputGeometry = ...):
        super().__init__(Geometry=geometry)

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        geometry = tree.inputs.geometry("Geometry")
        x, y, z = (
            vector_attribute(geometry, column.name, column.default)
            for column in (
                names.outputs.POSITION_GRADIENT_X,
                names.outputs.POSITION_GRADIENT_Y,
                names.outputs.POSITION_GRADIENT_Z,
            )
        )
        matrix_from_columns(x, y, z, g.Position().o.position) >> tree.outputs.matrix(
            "Transform"
        )
