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

from pathlib import Path

import bpy

from .support import AddonTestCase, api, cache_directory, simulation_handle


def select_only(*objects: bpy.types.Object):
    for obj in bpy.data.objects:
        obj.select_set(obj in objects)
    bpy.context.view_layer.objects.active = objects[0]


def loaded_cache_file(output_obj: bpy.types.Object) -> bpy.types.CacheFile:
    [modifier] = [
        modifier
        for modifier in output_obj.modifiers
        if modifier.type == "MESH_SEQUENCE_CACHE"
    ]
    return modifier.cache_file


class CopiedSimulationTestCase(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.sim_obj = api().add_simulation("Jelly")
        self.sim_obj.hide_set(False)
        bpy.ops.mesh.primitive_cube_add()
        self.cube = bpy.context.active_object
        self.cube.name = "Cube"
        api().add_input(self.sim_obj, self.cube)
        self.output = api().add_output(self.cube)

    def record_and_bake(self, sim_obj: bpy.types.Object, frames: int):
        api().record_input(sim_obj)
        api().bake(sim_obj, bake_frames=frames)
        api().wait_until_baked(sim_obj, timeout_sec=60)


class SharedCacheTest(CopiedSimulationTestCase):
    def test_shared_directory_is_only_overwritten_while_the_original_is_unloaded(self):
        self.record_and_bake(self.sim_obj, 3)
        clone = api().clone_simulation(self.sim_obj)
        clone.squishy_volumes.directory = str(cache_directory(self.sim_obj))
        self.assertEqual(cache_directory(clone), cache_directory(self.sim_obj))
        frame = bpy.context.scene.frame_start
        api().set_capture_range(clone, frame, frame)

        with self.assertRaises(RuntimeError):
            api().record_input(clone)
        self.assertEqual(api().baked_frames(self.sim_obj), 3)

        simulation_handle(self.sim_obj).drop()
        self.record_and_bake(clone, 2)
        self.assertEqual(api().baked_frames(clone), 2)


class AppendTest(CopiedSimulationTestCase):
    def setUp(self):
        super().setUp()
        self.record_and_bake(self.sim_obj, 3)
        self.source_directory = cache_directory(self.sim_obj)
        bpy.ops.wm.save_mainfile()
        self.source_path = Path(bpy.data.filepath)
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(self.work_dir / "target.blend"))

    def import_object(self, operator, name: str) -> bpy.types.Object:
        operator(directory=str(self.source_path / "Object"), filename=name)
        return bpy.data.objects[name]

    def test_output_keeps_showing_the_original_frames(self):
        output = self.import_object(bpy.ops.wm.append, "Cube - Output")
        bpy.ops.wm.save_mainfile()

        self.assertEqual(api().simulations(), [])
        shown_file = Path(bpy.path.abspath(loaded_cache_file(output).filepath))
        self.assertEqual(shown_file.resolve().parent, self.source_directory.resolve())

    def test_linked_simulation_is_ignored_after_reopening(self):
        self.import_object(bpy.ops.wm.link, "Jelly")
        self.assertEqual(api().simulations(), [])

        bpy.ops.wm.save_mainfile()
        bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)

        self.assertIn("Jelly", bpy.data.objects)
        self.assertEqual(api().simulations(), [])


class DeleteTest(CopiedSimulationTestCase):
    def test_deleted_simulation_is_ignored_while_inputs_refer_to_it(self):
        self.record_and_bake(self.sim_obj, 2)

        select_only(self.sim_obj)
        bpy.ops.object.delete()
        bpy.context.view_layer.update()

        self.assertEqual(self.cube.squishy_volumes.simulation, self.sim_obj)
        self.assertEqual(api().simulations(), [])
        self.assertFalse(api().is_input(self.cube))
        self.assertIsNone(simulation_handle(self.sim_obj))

    def test_saving_forgets_the_deleted_simulation(self):
        select_only(self.sim_obj)
        bpy.ops.object.delete()
        bpy.ops.wm.save_mainfile()
        bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)

        self.assertIsNone(bpy.data.objects["Cube"].squishy_volumes.simulation)
        self.assertNotIn("Jelly", bpy.data.objects)

    def test_saving_keeps_inputs_of_a_simulation_in_an_unlinked_collection(self):
        collection = bpy.data.collections.new("Setup")
        collection.use_fake_user = True
        for user in self.sim_obj.users_collection:
            user.objects.unlink(self.sim_obj)
        collection.objects.link(self.sim_obj)

        bpy.ops.wm.save_mainfile()
        bpy.context.scene.collection.children.link(collection)

        self.assertEqual(api().input_objects(self.sim_obj), [self.cube])
