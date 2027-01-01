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

from .support import AddonTestCase, addon, api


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

    def test_finds_only_simulations_made_before_0_4(self):
        api().add_simulation("Current")
        stored_types = {"Old Simulation": 1, "Old Input": 2, "Old Output": 3}
        for name, stored_type in stored_types.items():
            obj = bpy.data.objects.new(name, None)
            obj.bl_system_properties_get(do_create=True)["squishy_volumes"] = {
                "type": stored_type,
                "uuid": "0ea7125b-ce4a-4b27-b538-df0f468753ec",
            }

        unsupported = addon().properties.get_unsupported_simulation_objects()

        self.assertEqual([obj.name for obj in unsupported], ["Old Simulation"])
