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

from .support import AddonTestCase, add_mesh_object, addon, api


def add_object_from_before_0_4(name: str, stored_type: int):
    obj = bpy.data.objects.new(name, None)
    obj.bl_system_properties_get(do_create=True)["squishy_volumes"] = {
        "type": stored_type,
        "uuid": "0ea7125b-ce4a-4b27-b538-df0f468753ec",
    }


class SavedFileCompatTest(AddonTestCase):
    def test_visualization_socket_identifiers_stay_compatible(self):
        tree = addon().assets.create_geometry_nodes_visualize_particles()

        identifiers = {
            (item.in_out, item.name): item.identifier
            for item in tree.interface.items_tree
            if item.item_type == "SOCKET"
        }

        self.assertEqual(
            identifiers,
            {
                ("INPUT", "Geometry"): "Socket_0",
                ("INPUT", "Display As"): "Socket_1",
                ("INPUT", "Scale"): "Socket_2",
                ("INPUT", "Failed Scale"): "Socket_3",
                ("INPUT", "Radius Scale"): "Socket_4",
                ("INPUT", "Smooth Shading"): "Socket_6",
                ("INPUT", "Smooth Iterations"): "Socket_7",
                ("OUTPUT", "Geometry"): "Socket_8",
                ("INPUT", "Material"): "Socket_9",
            },
        )
        material_input = tree.interface.items_tree["Material"]
        self.assertEqual(material_input.socket_type, "NodeSocketMaterial")
        self.assertIsNone(material_input.default_value)

    def test_versions_are_compatible_like_in_cargo(self):
        is_compatible_version = addon().version.is_compatible_version
        cases = {
            ("0.4.0", "0.4.0"): True,
            ("0.4.2", "0.4.10"): True,
            ("0.4.2", "0.4.1"): False,
            ("0.4.0", "0.5.0"): False,
            ("0.5.0", "0.4.9"): False,
            ("0.4.0", "1.4.0"): False,
            ("1.2.3", "1.10.0"): True,
            ("1.2.3", "1.2.2"): False,
            ("1.2.3", "2.2.3"): False,
            ("", "0.4.0"): False,
        }
        for (stored, current), compatible in cases.items():
            with self.subTest(stored=stored, current=current):
                self.assertEqual(is_compatible_version(stored, current), compatible)

    def test_simulations_with_an_incompatible_version_are_not_used(self):
        usable = api().add_simulation("Usable")
        newer = api().add_simulation("Newer")
        cube = add_mesh_object("Cube")
        api().add_input(newer, cube)
        newer.squishy_volumes.version = "999.0.0"

        self.assertEqual(api().simulations(), [usable])
        self.assertFalse(api().is_input(cube))
        self.assertEqual(
            addon().properties.get_incompatible_simulation_objects(), [newer]
        )

    def test_removes_only_incompatible_simulations(self):
        usable = api().add_simulation("Usable")
        newer = api().add_simulation("Newer")
        cube = add_mesh_object("Cube")
        api().add_input(newer, cube)
        newer.squishy_volumes.version = "999.0.0"
        add_object_from_before_0_4("Old Simulation", stored_type=1)
        add_object_from_before_0_4("Old Input", stored_type=2)

        bpy.ops.scene.squishy_volumes_remove_incompatible_simulations()

        self.assertEqual(
            {obj.name for obj in bpy.data.objects}, {"Usable", "Cube", "Old Input"}
        )
        self.assertEqual(api().simulations(), [usable])
        self.assertIsNone(cube.squishy_volumes.simulation)

    def test_finds_only_simulations_made_before_0_4(self):
        api().add_simulation("Current")
        stored_types = {"Old Simulation": 1, "Old Input": 2, "Old Output": 3}
        for name, stored_type in stored_types.items():
            add_object_from_before_0_4(name, stored_type)

        incompatible = addon().properties.get_incompatible_simulation_objects()

        self.assertEqual([obj.name for obj in incompatible], ["Old Simulation"])
