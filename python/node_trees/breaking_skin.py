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
from nodebpy.builder import CustomGeometryGroup, FloatSocket

from ._shared import names
from .skin import Skin


def edge_length() -> FloatSocket:
    edge = g.EdgeVertices()
    return (edge.o.position_2 - edge.o.position_1).length()


class BreakingSkin(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Breaking Skin")
    _tree_properties: ClassVar[dict[str, Any]] = {"is_modifier": True}

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry()
        geometry = tree.inputs.geometry()
        sequence = tree.inputs.object("Sequence")
        reference = tree.inputs.object("Reference")
        breaking = tree.inputs.boolean(
            "Break",
            True,
            description="Delete the faces of edges that stretch beyond Break Stretch",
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

        skinned = Skin(Geometry=rest, Sequence=sequence, Reference=reference)

        with g.Frame("Edges Stretched beyond Break Stretch"):
            stretched = edge_length() > rest.o.rest_length * break_stretch

        with g.Frame("Remember Broken Edges"):
            zone = g.SimulationZone()
            state = zone.items.geometry(skinned, "State")
            broken = zone.items.boolean(False, "Broken")
            zone.output.node.state_items["Broken"].attribute_domain = "EDGE"
            was_broken = g.SampleIndex.edge.boolean(
                state.current, broken.current, g.Index()
            ).o.value
            skinned >> state.next
            (was_broken | stretched) >> broken.next

        with g.Frame("Delete the Faces of Broken Edges"):
            touches_broken = ~g.EvaluateOnDomain.edge.boolean(~broken.result).o.value
            deleted = g.DeleteGeometry.face(state.result, selection=touches_broken)

        with g.Frame("Skip Breaking"):
            g.Switch.geometry(breaking, skinned, deleted) >> output


ASSET = BreakingSkin
