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
            skin_modifier.node_group.name, versioned("Squishy Volumes Skin")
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
            [load_output] = output.modifiers
            props = load_output.cache_file.squishy_volumes
            self.assertEqual((props.kind, props.offset), (kind, 0))
        enabled = {
            attribute.name
            for attribute in self.cube.squishy_volumes.alembic_attributes
            if attribute.enabled
        }
        self.assertEqual(enabled, {"Position Gradient"})
