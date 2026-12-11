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

from bpy.types import ShaderNodeTree
from nodebpy import TreeBuilder
from nodebpy import shader as s
from nodebpy.builder import CustomShaderGroup

from ._shared import names


class BackfaceCullingMaterial(CustomShaderGroup):
    _name = names.versioned("Squishy Volumes Backface Culling")

    def _build_group(self, tree: TreeBuilder[ShaderNodeTree]):
        front = s.PrincipledBSDF(base_color=(0.8, 0.8, 0.8, 1.0), roughness=0.5)
        (
            s.MixShader(s.Geometry().o.backfacing, front, s.TransparentBSDF())
            >> s.MaterialOutput()
        )


MATERIAL = BackfaceCullingMaterial
MATERIAL_NAME = BackfaceCullingMaterial._name
MATERIAL_PROPERTIES = {"use_backface_culling": True}
