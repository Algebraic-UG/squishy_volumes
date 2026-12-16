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
    BooleanSocket,
    CustomGeometryGroup,
    FloatSocket,
    GeometrySocket,
    IntegerSocket,
)

from ._shared import names
from ._shared.attributes import integer_attribute
from ._shared.collider_bits import CompatibleColliderBits
from .skin import Skin, reference_particle

BREAKS = "sv_breaks"


def edge_length() -> FloatSocket:
    edge = g.EdgeVertices()
    return (edge.o.position_2 - edge.o.position_1).length()


def joins_incompatible_particles(
    mesh: GeometrySocket, vertex_bits: IntegerSocket
) -> BooleanSocket:
    edge = g.EdgeVertices()
    bits_1, bits_2 = (
        g.SampleIndex.point.integer(mesh, vertex_bits, vertex).o.value
        for vertex in (edge.o.vertex_index_1, edge.o.vertex_index_2)
    )
    return ~CompatibleColliderBits(bits_1, bits_2).o.compatible


class BreakingSkin(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Breaking Skin")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry()
        geometry = tree.inputs.geometry()
        sequence = tree.inputs.object("Sequence")
        reference = tree.inputs.object("Reference")
        mode = tree.inputs.menu(
            "Mode",
            "Break",
            description="Break deletes the faces of edges that stretch beyond "
            "Break Stretch or join particles on different sides of a collider. "
            f"Mark Breaks keeps the mesh in place and stores these edges as {BREAKS}",
        )
        break_stretch = tree.inputs.float(
            "Break Stretch",
            2.0,
            min_value=1.0,
            description="How many times its original length "
            "an edge stretches before it breaks",
        )

        with g.Frame("Rest Edge Lengths"):
            rest = g.CaptureAttribute.edge(
                geometry, items={"Rest Length": edge_length()}
            )

        with g.Frame("Reference Particles"):
            bound = g.CaptureAttribute.point(
                rest, items={"Particle": reference_particle(g.ObjectInfo(reference))}
            )

        skinned = Skin(Geometry=bound, Sequence=sequence, Reference=reference)

        with g.Frame("Edges Stretched beyond Break Stretch"):
            stretched = edge_length() > rest.o.rest_length * break_stretch

        with g.Frame("Edges between Incompatible Particles"):
            particles = g.ObjectInfo(sequence).o.geometry
            particle_bits = integer_attribute(
                particles, names.outputs.COLLIDER_BITS.name
            )
            vertex_bits = g.SampleIndex.point.integer(
                particles, particle_bits, bound.o.particle
            ).o.value
            incompatible = joins_incompatible_particles(skinned, vertex_bits)

        with g.Frame("Remember Broken Edges"):
            zone = g.SimulationZone()
            state = zone.items.geometry(skinned, "State")
            broken = zone.items.boolean(False, "Broken")
            zone.output.node.state_items["Broken"].attribute_domain = "EDGE"
            was_broken = g.SampleIndex.edge.boolean(
                state.current, broken.current, g.Index()
            ).o.value
            skinned >> state.next
            (was_broken | stretched | incompatible) >> broken.next

        with g.Frame("Delete the Faces of Broken Edges"):
            touches_broken = ~g.EvaluateOnDomain.edge.boolean(~broken.result).o.value
            deleted = g.DeleteGeometry.face(state.result, selection=touches_broken)

        with g.Frame("Mark Broken Edges on the Unmoved Mesh"):
            marked = g.StoreNamedAttribute.edge.boolean(
                geometry,
                name=BREAKS,
                value=g.SampleIndex.edge.boolean(
                    state.result, broken.result, g.Index()
                ).o.value,
            )

        (
            g.MenuSwitch.geometry(
                mode, {"Skin": skinned, "Break": deleted, "Mark Breaks": marked}
            )
            >> output
        )


ASSET = BreakingSkin
