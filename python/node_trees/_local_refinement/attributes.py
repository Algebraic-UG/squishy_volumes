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

from dataclasses import dataclass
from typing import Any, Literal

from bpy.types import GeometryNodeTree
from nodebpy import TreeBuilder
from nodebpy import geometry as g
from nodebpy.builder import CustomGeometryGroup
from nodebpy.types import InputBoolean, InputGeometry, InputInteger, InputVector

from .._shared import names

_Domain = Literal["POINT", "EDGE", "FACE", "CORNER"]
_Mix = Literal["SUM", "ROUNDED_SUM", "ANY", "LERP", "NONE"]


@dataclass(frozen=True)
class AttributeType:
    listed_as: str
    read_as: str
    mix: _Mix


TYPES = {
    "FLOAT": AttributeType("Float", "FLOAT", "SUM"),
    "INT": AttributeType("Integer", "INT", "ROUNDED_SUM"),
    "INT8": AttributeType("8-Bit Integer", "INT", "ROUNDED_SUM"),
    "BOOLEAN": AttributeType("Boolean", "BOOLEAN", "ANY"),
    "FLOAT_VECTOR": AttributeType("Vector", "FLOAT_VECTOR", "SUM"),
    "FLOAT2": AttributeType("2D Vector", "FLOAT_VECTOR", "SUM"),
    "FLOAT_COLOR": AttributeType("Color", "FLOAT_COLOR", "LERP"),
    "BYTE_COLOR": AttributeType("Byte Color", "FLOAT_COLOR", "LERP"),
    "QUATERNION": AttributeType("Quaternion", "QUATERNION", "LERP"),
    "FLOAT4X4": AttributeType("4x4 Matrix", "FLOAT4X4", "NONE"),
}
_LISTED_DOMAIN = {
    "POINT": "Point",
    "EDGE": "Edge",
    "FACE": "Face",
    "CORNER": "Face Corner",
}
_LERP = {"FLOAT_COLOR": g.Mix.color, "QUATERNION": g.Mix.rotation}


def interpolated_domains(data_type: str) -> tuple[_Domain, ...]:
    if TYPES[data_type].mix == "NONE":
        return ("EDGE", "FACE")
    return ("POINT", "EDGE", "FACE", "CORNER")


def _bilinear_weights(uw):
    u, w = uw.x, uw.y
    return ((1 - u) * (1 - w), u * (1 - w), u * w, (1 - u) * w)


def _bilinear(mix: _Mix, read_as: str, values, uw):
    if mix == "LERP":
        lerp = _LERP[read_as]
        bottom = lerp(uw.x, values[0], values[1])
        top = lerp(uw.x, values[3], values[2])
        return lerp(uw.y, bottom, top)
    weights = _bilinear_weights(uw)
    if mix == "ANY":
        hits = [(weight > 0) & value for weight, value in zip(weights, values)]
        return (hits[0] | hits[1]) | (hits[2] | hits[3])
    if read_as == "FLOAT_VECTOR":
        terms = [value.scale(weight) for weight, value in zip(weights, values)]
    else:
        terms = [weight * value for weight, value in zip(weights, values)]
    total = (terms[0] + terms[1]) + (terms[2] + terms[3])
    return round(total) if mix == "ROUNDED_SUM" else total


FIELD_INPUTS = ("First Corner", "UW", "Source Face", "Side Edge", "On Side")
MATERIAL_INDEX = "material_index"
FIXED_AFTER_JOIN = {("INT", "FACE"): MATERIAL_INDEX}


def _field_inputs(tree) -> dict:
    return {
        "First Corner": tree.inputs.integer("First Corner", 0, hide_value=True),
        "UW": tree.inputs.vector("UW", hide_value=True),
        "Source Face": tree.inputs.integer("Source Face", 0, hide_value=True),
        "Side Edge": tree.inputs.integer("Side Edge", 0, hide_value=True),
        "On Side": tree.inputs.boolean("On Side", False, hide_value=True),
    }


def at_first_vertex(point_value):
    first_vertex = g.VertexOfCorner(g.CornersOfFace(sort_index=0)).o.vertex_index
    return g.EvaluateAtIndex.point.integer(point_value, first_vertex).o.value


class RefineAttribute(CustomGeometryGroup):
    _name = "Squishy Volumes Local Refinement Attribute"
    _data_type: str = "FLOAT"
    _domain: _Domain = "POINT"

    def __init__(
        self,
        mesh: InputGeometry = ...,
        original: InputGeometry = None,
        fields: dict | None = None,
        *,
        data_type: str = "FLOAT",
        domain: _Domain = "POINT",
    ):
        self._data_type = data_type
        self._domain = domain
        super().__init__(Mesh=mesh, Original=original, **(fields or {}))

    def _group_name(self) -> str:
        return names.versioned(f"{self._name} ({self._data_type}, {self._domain})")

    def _build_group(self, tree: TreeBuilder[Any]) -> None:
        output = tree.outputs.geometry("Mesh")
        mesh = tree.inputs.geometry("Mesh")
        original = tree.inputs.geometry("Original")
        fields = _field_inputs(tree)
        kind = TYPES[self._data_type]

        with g.Frame("Every Attribute of This Type and Domain"):
            attribute_names = g.GetAttributeNames(
                original,
                filter_data_type=True,
                data_type=kind.listed_as,
                filter_domain=True,
                domain=_LISTED_DOMAIN[self._domain],
            ).o.names
            zone = g.RepeatZone(g.ListLength.string(attribute_names))
            geometry = zone.items.geometry(mesh, "Mesh")
            name = g.GetListItem.string(
                attribute_names, zone.iteration, structure_type="SINGLE"
            ).o.value
            attribute = g.NamedAttribute(name, data_type=kind.read_as).o.attribute

        with g.Frame(self._value_frame()):
            selection, value = self._value(original, attribute, fields)

        with g.Frame("Stored on the Pieces under the Same Name and Domain"):
            stored = g.StoreNamedAttribute(
                geometry.current,
                selection=selection,
                name=name,
                value=value,
                data_type=self._data_type,
                domain=self._domain,
            )
            if skipped := FIXED_AFTER_JOIN.get((self._data_type, self._domain)):
                stored = g.Switch.geometry(
                    g.Compare.string.equal(name, skipped), stored, geometry.current
                )
            stored >> geometry.next
            geometry.result >> output

    def _value_frame(self) -> str:
        return {
            "EDGE": "Original Edge's Value on Its Sides, Default Inside",
            "FACE": "Source Face's Value",
        }.get(self._domain, "Bilinear over the Source Face's Corners")

    def _sample(self, original, attribute, index, domain):
        read_as = TYPES[self._data_type].read_as
        return g.SampleIndex(
            original, attribute, index, data_type=read_as, domain=domain
        ).o.value

    def _value(self, original, attribute, fields):
        if self._domain == "EDGE":
            value = self._sample(original, attribute, fields["Side Edge"], "EDGE")
            return fields["On Side"], value
        if self._domain == "FACE":
            return True, self._sample(
                original, attribute, fields["Source Face"], "FACE"
            )
        first_corner = fields["First Corner"]
        values = [
            self._sample(original, attribute, first_corner + k, "CORNER")
            for k in range(4)
        ]
        kind = TYPES[self._data_type]
        return True, _bilinear(kind.mix, kind.read_as, values, fields["UW"])


class RefineAttributes(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Attributes")

    def __init__(
        self,
        mesh: InputGeometry = ...,
        original: InputGeometry = None,
        first_corner: InputInteger = 0,
        uw: InputVector = (0.0, 0.0, 0.0),
        source_face: InputInteger = 0,
        side_edge: InputInteger = 0,
        on_side: InputBoolean = False,
    ):
        values = (first_corner, uw, source_face, side_edge, on_side)
        super().__init__(
            Mesh=mesh, Original=original, **dict(zip(FIELD_INPUTS, values))
        )

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        output = tree.outputs.geometry("Mesh")
        mesh = tree.inputs.geometry("Mesh")
        original = tree.inputs.geometry("Original")
        fields = _field_inputs(tree)

        with g.Frame("Source Face Read at Each Piece Face's First Vertex"):
            fields["Source Face"] = at_first_vertex(fields["Source Face"])

        for domain in ("POINT", "CORNER", "EDGE", "FACE"):
            with g.Frame(f"{domain.title()} Attributes"):
                for data_type in TYPES:
                    if domain in interpolated_domains(data_type):
                        mesh = RefineAttribute(
                            mesh, original, fields, data_type=data_type, domain=domain
                        )
        mesh >> output
