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
from mathutils import Vector

from .support import AddonTestCase, add_mesh_object, addon

COLUMNS, ROWS = 5, 4
SEAM_COLUMN = 2
MARKED = {(1, 1), (2, 1), (2, 2), (4, 3)}


def face_index(i: int, j: int) -> int:
    return j * COLUMNS + i


def grid() -> bpy.types.Object:
    obj = add_mesh_object("Grid")
    vertices = [(i, j, 0) for j in range(ROWS + 1) for i in range(COLUMNS + 1)]
    faces = [
        (
            j * (COLUMNS + 1) + i,
            j * (COLUMNS + 1) + i + 1,
            (j + 1) * (COLUMNS + 1) + i + 1,
            (j + 1) * (COLUMNS + 1) + i,
        )
        for j in range(ROWS)
        for i in range(COLUMNS)
    ]
    obj.data.from_pydata(vertices, [], faces)
    return obj


def uv_of(column: int, position: Vector) -> tuple[float, float]:
    island_offset = 0.5 if column >= SEAM_COLUMN else 0.0
    return (0.1 * position.x + island_offset, 0.1 * position.y)


def add_attributes(obj: bpy.types.Object):
    mesh = obj.data
    for name in ("Even", "Odd"):
        mesh.materials.append(bpy.data.materials.new(name))
    source = mesh.attributes.new("source", "INT", "FACE")
    material_index = mesh.attributes.new("material_index", "INT", "FACE")
    selection = mesh.attributes.new("refine", "BOOLEAN", "FACE")
    uv_map = mesh.uv_layers.new(name="UVMap")
    for face in mesh.polygons:
        i, j = face.index % COLUMNS, face.index // COLUMNS
        source.data[face.index].value = face.index
        material_index.data[face.index].value = face.index % 2
        selection.data[face.index].value = (i, j) in MARKED
        for corner in face.loop_indices:
            position = mesh.vertices[mesh.loops[corner].vertex_index].co
            uv_map.uv[corner].vector = uv_of(i, position)


def refine(obj: bpy.types.Object) -> bpy.types.Mesh:
    modifier = obj.modifiers.new("Refine", "NODES")
    modifier.node_group = addon().assets.create_geometry_nodes_local_refinement()
    identifier = modifier.node_group.interface.items_tree["Selection"].identifier
    selection = getattr(modifier.properties.inputs, identifier)
    selection.type = "ATTRIBUTE"
    selection.attribute_name = "refine"
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.data


def defects(mesh: bpy.types.Mesh) -> int:
    found = 0
    for edge in mesh.edges:
        a, b = (mesh.vertices[v].co for v in edge.vertices)
        if (b - a).length_squared < 1e-10:
            found += 1
            continue
        for vertex in mesh.vertices:
            if vertex.index in edge.vertices:
                continue
            t = (vertex.co - a).dot(b - a) / (b - a).length_squared
            if 1e-5 < t < 1 - 1e-5 and (a.lerp(b, t) - vertex.co).length < 1e-5:
                found += 1
    return found


class LocalRefinementTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.obj = grid()
        add_attributes(self.obj)
        self.refined = refine(self.obj)

    def source_column(self, face: bpy.types.MeshPolygon) -> int:
        return self.refined.attributes["source"].data[face.index].value % COLUMNS

    def test_refines_each_marked_face_by_its_split_sides(self):
        mesh = self.refined
        self.assertEqual(
            (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)), (46, 79, 34)
        )

    def test_keeps_the_mesh_all_quads_without_t_junctions_or_collapsed_edges(self):
        self.assertEqual({len(face.vertices) for face in self.refined.polygons}, {4})
        self.assertEqual(defects(self.refined), 0)

    def test_keeps_the_uv_seam(self):
        mesh = self.refined
        uv_map = mesh.uv_layers["UVMap"]
        for face in mesh.polygons:
            for corner in face.loop_indices:
                position = mesh.vertices[mesh.loops[corner].vertex_index].co
                expected = uv_of(self.source_column(face), position)
                for found, wanted in zip(
                    uv_map.uv[corner].vector, expected, strict=True
                ):
                    self.assertAlmostEqual(found, wanted, places=5)

    def test_refined_faces_keep_their_material(self):
        mesh = self.refined
        found = [
            mesh.attributes["material_index"].data[face.index].value
            for face in mesh.polygons
        ]
        expected = [
            mesh.attributes["source"].data[face.index].value % 2
            for face in mesh.polygons
        ]
        self.assertEqual(found, expected)
