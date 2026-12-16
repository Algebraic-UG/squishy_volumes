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

import math

import bpy
from mathutils import Vector

from .support import AddonTestCase, add_mesh_object, addon, api, versioned

STRETCH_X = ((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def modifier_input(modifier: bpy.types.Modifier, name: str):
    identifier = modifier.node_group.interface.items_tree[name].identifier
    return getattr(modifier.properties.inputs, identifier).value


def particles(name: str, positions, gradients) -> bpy.types.Object:
    pointcloud = bpy.data.pointclouds.new(name)
    pointcloud.resize(len(positions))
    pointcloud.attributes["position"].data.foreach_set(
        "vector", [c for position in positions for c in position]
    )
    for axis, column in enumerate("xyz"):
        attribute = pointcloud.attributes.new(
            f"position_gradient_{column}", "FLOAT_VECTOR", "POINT"
        )
        attribute.data.foreach_set(
            "vector", [c for gradient in gradients for c in gradient[axis]]
        )
    obj = bpy.data.objects.new(name, pointcloud)
    obj.rotation_euler.x = math.radians(-90)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def skinned_positions(
    sequence: bpy.types.Object, reference: bpy.types.Object
) -> list[Vector]:
    skin = add_mesh_object("Skin")
    skin.data.from_pydata([(1.5, 0.0, 0.0), (5.5, 0.0, 0.0)], [], [])
    skin.location = (0.0, 1.0, 0.0)
    modifier = skin.modifiers.new("Skin", "NODES")
    modifier.node_group = addon().assets.create_geometry_nodes_skin()
    api().set_modifier_input(modifier, "Sequence", sequence)
    api().set_modifier_input(modifier, "Reference", reference)
    evaluated = skin.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [vertex.co.copy() for vertex in evaluated.data.vertices]


class SkinDeformationTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.reference = particles(
            "Reference", [(1.0, 0.0, 1.0), (5.0, 0.0, 1.0)], [IDENTITY, IDENTITY]
        )

    def assert_positions(self, found: list[Vector], expected):
        for position, expected_position in zip(found, expected, strict=True):
            for component, expected_component in zip(
                position, expected_position, strict=True
            ):
                self.assertAlmostEqual(component, expected_component, places=5)

    def test_points_move_and_stretch_with_their_nearest_particle(self):
        sequence = particles(
            "Sequence", [(1.0, 0.0, 1.0), (5.0, 0.0, 1.0)], [STRETCH_X, IDENTITY]
        )
        sequence.location = (0.0, 0.0, 2.0)

        found = skinned_positions(sequence, self.reference)

        self.assert_positions(found, [(2.0, 0.0, 2.0), (5.5, 0.0, 2.0)])

    def test_points_stay_while_the_sequence_shows_no_particles(self):
        sequence = bpy.data.objects.new("Sequence", bpy.data.pointclouds.new("Empty"))

        found = skinned_positions(sequence, self.reference)

        self.assert_positions(found, [(1.5, 0.0, 0.0), (5.5, 0.0, 0.0)])


class AddSkinOperatorTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.sim_obj = api().add_simulation("Jelly")
        self.cube = add_mesh_object("Cube")
        api().add_input(self.sim_obj, self.cube)
        self.skin = add_mesh_object("Skin")
        self.skin.modifiers.new("Subdivision", "SUBSURF")
        bpy.context.view_layer.objects.active = self.skin

    def test_adds_a_skin_that_follows_a_new_sequence_and_still(self):
        bpy.ops.object.squishy_volumes_add_skin(input_name="Cube")

        skin_modifier = self.skin.modifiers[-1]
        self.assertEqual(
            skin_modifier.node_group.name, versioned("Squishy Volumes Breaking Skin")
        )
        sequence = modifier_input(skin_modifier, "Sequence")
        reference = modifier_input(skin_modifier, "Reference")
        self.assertEqual(
            (sequence.name, reference.name),
            ("Cube - Skin Sequence", "Cube - Skin Reference"),
        )
        self.assertEqual(
            set(api().output_objects(self.sim_obj, self.cube)), {sequence, reference}
        )
        for output, kind in ((sequence, "SEQUENCE"), (reference, "STILL")):
            self.assertEqual((output.hide_viewport, output.hide_render), (True, True))
            [load_output] = output.modifiers
            props = load_output.cache_file.squishy_volumes
            self.assertEqual((props.kind, props.offset), (kind, 0))
        enabled = {
            attribute.name
            for attribute in self.cube.squishy_volumes.alembic_attributes
            if attribute.enabled
        }
        self.assertEqual(enabled, {"Position Gradient", "Collider Bits"})


def set_particles(obj: bpy.types.Object, positions, gradients):
    pointcloud = obj.data
    pointcloud.attributes["position"].data.foreach_set(
        "vector", [c for position in positions for c in position]
    )
    for axis, column in enumerate("xyz"):
        pointcloud.attributes[f"position_gradient_{column}"].data.foreach_set(
            "vector", [c for gradient in gradients for c in gradient[axis]]
        )
    pointcloud.update_tag()


def breaking_skin(
    sequence: bpy.types.Object, reference: bpy.types.Object, xs
) -> bpy.types.Object:
    skin = add_mesh_object("Skin")
    skin.data.from_pydata(
        [(x, y, 0.0) for x in xs for y in (-0.5, 0.5)],
        [],
        [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(xs) - 1)],
    )
    modifier = skin.modifiers.new("Breaking Skin", "NODES")
    modifier.node_group = addon().assets.create_geometry_nodes_breaking_skin()
    for name, value in {
        "Sequence": sequence,
        "Reference": reference,
        "Break Stretch": 1.5,
    }.items():
        api().set_modifier_input(modifier, name, value)
    return skin


def face_counts(skin: bpy.types.Object, sequence: bpy.types.Object, frames):
    counts = []
    for frame, (positions, gradients) in enumerate(frames, start=1):
        set_particles(sequence, positions, gradients)
        bpy.context.scene.frame_set(frame)
        evaluated = skin.evaluated_get(bpy.context.evaluated_depsgraph_get())
        counts.append(len(evaluated.data.polygons))
    return counts


class BreakingSkinTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        rest = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0)]
        reference = particles("Reference", rest, [IDENTITY, IDENTITY])
        self.sequence = particles("Sequence", rest, [IDENTITY, IDENTITY])
        self.skin = breaking_skin(self.sequence, reference, (-0.5, 0.5, 1.5, 2.5))

    def face_counts(self, frames) -> list[int]:
        return face_counts(self.skin, self.sequence, frames)

    def test_separating_particles_delete_the_faces_between_them_for_good(self):
        together = ([(0.0, 0.0, 0.0), (2.0, 0.0, 0.0)], [IDENTITY, IDENTITY])
        apart = ([(0.0, 0.0, 0.0), (3.0, 0.0, 0.0)], [IDENTITY, IDENTITY])

        counts = self.face_counts([together, apart, together])

        self.assertEqual(counts, [3, 2, 2])


def set_collider_bits(obj: bpy.types.Object, bits):
    attribute = obj.data.attributes.new("collider_bits", "FLOAT2", "POINT")
    attribute.data.foreach_set(
        "vector", [float(c) for side, near in bits for c in (side, near)]
    )


class BreakingSkinColliderTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        rest = [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0)]
        reference = particles("Reference", rest, [IDENTITY, IDENTITY])
        self.sequence = particles("Sequence", rest, [IDENTITY, IDENTITY])
        self.skin = breaking_skin(self.sequence, reference, (-0.5, 0.5, 1.5, 2.5))
        self.still = (rest, [IDENTITY, IDENTITY])

    def face_counts_with(self, bits) -> list[int]:
        set_collider_bits(self.sequence, bits)
        return face_counts(self.skin, self.sequence, [self.still])

    def test_particles_on_different_sides_of_a_collider_break_the_faces_between_them(
        self,
    ):
        self.assertEqual(self.face_counts_with([(0, 1), (1, 1)]), [2])

    def test_particles_on_the_same_side_of_a_collider_break_nothing(self):
        self.assertEqual(self.face_counts_with([(1, 1), (1, 1)]), [3])

    def test_particles_near_different_colliders_break_nothing(self):
        self.assertEqual(self.face_counts_with([(1, 1), (0, 2)]), [3])


def stretch_x(factor: float):
    return ((factor, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


ROW = range(10)


def row(place, stretch):
    return [(place(x), 0.0, 0.0) for x in ROW], [stretch_x(stretch(x)) for x in ROW]


def necked(x: float) -> float:
    if x < 3.5:
        return x
    if x < 5.5:
        return 3.5 + 1.3 * (x - 3.5)
    return x + 0.6


class BreakingSkinRowTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.rest = row(float, lambda x: 1.0)
        reference = particles("Reference", *self.rest)
        self.sequence = particles("Sequence", *self.rest)
        self.skin = breaking_skin(self.sequence, reference, (0.0, 3.0, 6.0, 9.0))

    def face_counts(self, frames) -> list[int]:
        return face_counts(self.skin, self.sequence, frames)

    def test_a_uniform_stretch_breaks_every_stretched_face(self):
        stretched = row(lambda x: 3.0 * x, lambda x: 3.0)

        self.assertEqual(self.face_counts([self.rest, stretched]), [3, 0])

    def test_a_neck_without_a_gap_breaks_nothing(self):
        neck = row(necked, lambda x: 1.3 if 3.5 < x < 5.5 else 1.0)

        self.assertEqual(self.face_counts([self.rest, neck]), [3, 3])

    def test_a_gap_breaks_the_face_across_it(self):
        gap = row(lambda x: x if x < 4.5 else x + 3.0, lambda x: 1.0)

        self.assertEqual(self.face_counts([self.rest, gap]), [3, 2])

    def test_nothing_breaks_when_only_skinning(self):
        api().set_modifier_input(self.skin.modifiers[-1], "Mode", "Skin")
        gap = row(lambda x: x if x < 4.5 else x + 3.0, lambda x: 1.0)

        self.assertEqual(self.face_counts([self.rest, gap]), [3, 3])

    def test_marking_breaks_keeps_the_mesh_in_place_and_marks_the_gap(self):
        api().set_modifier_input(self.skin.modifiers[-1], "Mode", "Mark Breaks")
        gap = row(lambda x: x if x < 4.5 else x + 3.0, lambda x: 1.0)
        self.face_counts([self.rest, gap])

        mesh = self.skin.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        breaks = mesh.attributes["sv_breaks"].data
        broken = sorted(
            sorted(mesh.vertices[v].co.x for v in edge.vertices)
            for edge, mark in zip(mesh.edges, breaks)
            if mark.value
        )
        self.assertEqual(
            [tuple(v.co) for v in mesh.vertices],
            [tuple(v.co) for v in self.skin.data.vertices],
        )
        self.assertEqual(broken, [[3.0, 6.0], [3.0, 6.0]])
