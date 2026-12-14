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

import bpy
from bpy.types import GeometryNodeTree
from nodebpy import TreeBuilder
from nodebpy import geometry as g
from nodebpy.builder import CustomGeometryGroup

from .._shared import names
from .template_data import NINTHS, TEMPLATES, Template, all_problems

PREFIX = "local_refinement_template_"
TEMPLATE_PATTERN = f"{PREFIX}*"
KIND = f"{PREFIX}kind"
CORNER = f"{PREFIX}k"
SIDE = f"{PREFIX}s"
THIRD = f"{PREFIX}t"
EDGE_SIDE = f"{PREFIX}edge_side"
ON_SIDE = f"{PREFIX}on_side"


def _store(mesh: bpy.types.Mesh, name: str, kind: str, domain: str, values):
    mesh.attributes.new(name, kind, domain).data.foreach_set("value", list(values))


def _mesh(template: Template, name: str) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(
        [(v.u / NINTHS, v.w / NINTHS, 0.0) for v in template.vertices],
        list(template.edges),
        [list(face) for face in template.faces],
    )
    if mesh.validate():
        raise ValueError(f"{name}: Blender changed the template mesh")
    vertices = template.vertices
    _store(mesh, KIND, "INT", "POINT", (int(v.kind) for v in vertices))
    _store(mesh, CORNER, "INT", "POINT", (v.k for v in vertices))
    _store(mesh, SIDE, "INT", "POINT", (v.s for v in vertices))
    _store(mesh, THIRD, "INT", "POINT", (v.t for v in vertices))
    by_vertices = dict(zip(template.edges, template.edge_sides))
    sides = [by_vertices[tuple(sorted(e.vertices))] for e in mesh.edges]
    _store(mesh, EDGE_SIDE, "INT", "EDGE", (s or 0 for s in sides))
    _store(mesh, ON_SIDE, "BOOLEAN", "EDGE", (s is not None for s in sides))
    return mesh


def template_object(template: Template) -> bpy.types.Object:
    name = names.versioned(
        f"Squishy Volumes Local Refinement Template {template.mask:04b}"
    )
    if existing := bpy.data.objects.get(name):
        return existing
    return bpy.data.objects.new(name, _mesh(template, name))


class Templates(CustomGeometryGroup):
    _name = names.versioned("Squishy Volumes Local Refinement Templates")

    def _build_group(self, tree: TreeBuilder[GeometryNodeTree]):
        if problems := all_problems():
            raise ValueError("\n".join(problems))
        output = tree.outputs.geometry("Templates")
        meshes = [g.ObjectInfo(template_object(t)).o.geometry for t in TEMPLATES]
        g.GeometryToInstance(*meshes) >> output
