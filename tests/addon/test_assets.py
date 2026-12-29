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

import shutil
from unittest import mock

import bpy

from .support import AddonTestCase, add_mesh_object, addon, api, versioned


def assets():
    return addon().assets


def remaining_vertices(obj: bpy.types.Object) -> int:
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return len(evaluated.data.vertices)


class AssetsTest(AddonTestCase):
    def save_and_reopen(self):
        path = str(self.work_dir / "test.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)

    def add_particle_input(self, sim_obj: bpy.types.Object, name: str):
        obj = add_mesh_object(name)
        api().add_input(sim_obj, obj)
        return obj

    def test_node_groups_work_without_the_asset_file(self):
        points = add_mesh_object("Points")
        points.data.from_pydata([(0, 0, 0), (1.5, 0, 0), (0, 0, -2.5)], [], [])
        api().restrict_view(points, name="View", fit_vertices=False)
        unreachable = assets().ASSET_FILE_PATH.with_suffix(".unreachable")
        assets().ASSET_FILE_PATH.rename(unreachable)
        self.addCleanup(unreachable.rename, assets().ASSET_FILE_PATH)

        self.save_and_reopen()

        points = bpy.data.objects["Points"]
        [modifier] = points.modifiers
        self.assertIsNone(modifier.node_group.library)
        self.assertEqual(remaining_vertices(points), 1)

    def test_reuses_versioned_node_groups_after_reopening(self):
        ball = self.add_particle_input(api().add_simulation("Jelly"), "Ball")
        api().add_goals(ball)

        self.save_and_reopen()
        cube = self.add_particle_input(api().add_simulation("Wobble"), "Cube")
        cone = self.add_particle_input(bpy.data.objects["Jelly"], "Cone")
        api().add_goals(cone)

        self.assertEqual(
            {
                modifier.node_group.name
                for obj in [bpy.data.objects["Ball"], cube, cone]
                for modifier in obj.modifiers
                if modifier.type == "NODES"
            },
            {
                versioned("Squishy Volumes Generate Particles"),
                versioned("Squishy Volumes Set Goals"),
            },
        )

    def test_only_development_builds_schedule_asset_reload(self):
        for development in (False, True):
            with mock.patch.object(
                assets(), "_is_development_build", return_value=development
            ):
                assets().schedule_asset_reload()
            registered = bpy.app.timers.is_registered(assets().reload_assets)
            if registered:
                bpy.app.timers.unregister(assets().reload_assets)
            self.assertEqual(registered, development)

    def test_development_builds_link_and_reload_a_rebuilt_asset_file(self):
        asset_file = self.work_dir / "assets.blend"
        shutil.copy(assets().ASSET_FILE_PATH, asset_file)
        self.enterContext(mock.patch.object(assets(), "ASSET_FILE_PATH", asset_file))
        self.enterContext(
            mock.patch.object(assets(), "_is_development_build", return_value=True)
        )

        group = assets().create_geometry_nodes_restrict_view()
        self.assertEqual(bpy.path.abspath(group.library.filepath), str(asset_file))

        rebuilt = bpy.data.node_groups.new(group.name, "GeometryNodeTree")
        rebuilt.nodes.new("NodeGroupOutput")
        bpy.data.libraries.write(str(asset_file), {rebuilt}, fake_user=True)
        bpy.data.node_groups.remove(rebuilt)
        assets().reload_assets()

        reloaded = next(group for group in bpy.data.node_groups if group.library)
        self.assertEqual(len(reloaded.nodes), 1)

    def test_reloading_a_rebuilt_asset_file_updates_the_simulation_bakes(self):
        unrelated_file = self.work_dir / "assets.blend"
        asset_file = self.work_dir / "addon" / "assets.blend"
        asset_file.parent.mkdir()
        self.enterContext(mock.patch.object(assets(), "ASSET_FILE_PATH", asset_file))

        def write_zone_group(path):
            group = bpy.data.node_groups.new("Zone", "GeometryNodeTree")
            zone_input = group.nodes.new("GeometryNodeSimulationInput")
            zone_output = group.nodes.new("GeometryNodeSimulationOutput")
            zone_input.pair_with_output(zone_output)
            bpy.data.libraries.write(str(path), {group}, fake_user=True)
            bpy.data.node_groups.remove(group)

        def bake_ids(obj: bpy.types.Object) -> list[int]:
            [modifier] = obj.modifiers
            return [bake.bake_id for bake in modifier.bakes]

        def add_zone_modifier(name: str, group) -> bpy.types.Object:
            obj = add_mesh_object(name)
            obj.modifiers.new("Zone", "NODES").node_group = group
            return obj

        def link_and_rebuild(name, path):
            write_zone_group(path)
            with bpy.data.libraries.load(str(path), link=True, relative=True) as (
                _src,
                dst,
            ):
                dst.node_groups = ["Zone"]
            obj = add_zone_modifier(name, dst.node_groups[0])
            write_zone_group(path)
            return obj

        unrelated = link_and_rebuild("Unrelated", unrelated_file)
        stale = link_and_rebuild("Stale", asset_file)
        unrelated_before = bake_ids(unrelated)
        before = bake_ids(stale)

        assets().reload_assets()

        fresh = add_zone_modifier("Fresh", stale.modifiers[0].node_group)
        self.assertEqual(bake_ids(unrelated), unrelated_before)
        self.assertNotEqual(bake_ids(fresh), before)
        self.assertEqual(bake_ids(stale), bake_ids(fresh))
