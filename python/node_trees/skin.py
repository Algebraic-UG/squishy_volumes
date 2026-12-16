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
    GeometrySocket,
    IntegerSocket,
    MatrixSocket,
    VectorSocket,
)

from ._shared import names
from ._shared.matrix import self_matrix
from ._shared.particle_transform import ParticleTransform


def particle_transform(particles: GeometrySocket, index: IntegerSocket) -> MatrixSocket:
    transform = ParticleTransform(particles).o.transform
    return g.SampleIndex.point.matrix(particles, transform, index).o.value


def world_position() -> VectorSocket:
    return g.Position().o.position.transform(self_matrix())


def reference_particle(reference: g.ObjectInfo) -> IntegerSocket:
    return g.SampleNearest.point(
        reference.o.geometry,
        world_position().transform(reference.o.transform.invert()),
    ).o.index


class Skin(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Skin")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry()
        geometry = tree.inputs.geometry()
        sequence = g.ObjectInfo(tree.inputs.object("Sequence"))
        reference = g.ObjectInfo(tree.inputs.object("Reference"))

        with g.Frame("Find Reference Particle"):
            nearest = reference_particle(reference)

        with g.Frame("Transform to Reference Particle Space"):
            rest = reference.o.transform @ particle_transform(
                reference.o.geometry, nearest
            )
            in_particle_space = world_position().transform(rest.invert())

        with g.Frame("Transform back to World Space with Current"):
            current = sequence.o.transform @ particle_transform(
                sequence.o.geometry, nearest
            )
            skinned = g.SetPosition(
                geometry,
                position=in_particle_space.transform(self_matrix().invert() @ current),
            )

        with g.Frame("Skip While an Output Is Empty"):
            loaded = (
                g.DomainSize(sequence.o.geometry, component="POINTCLOUD").o.point_count
                > 0
            ) & (
                g.DomainSize(reference.o.geometry, component="POINTCLOUD").o.point_count
                > 0
            )
            g.Switch.geometry(loaded, geometry, skinned) >> output


ASSET = Skin
