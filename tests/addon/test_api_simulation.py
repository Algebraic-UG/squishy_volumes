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

from .support import (
    AddonTestCase,
    add_mesh_object,
    addon,
    api,
    cache_directory,
    make_input,
    marker_frames,
    simulation_handle,
)


class AddSimulationTest(AddonTestCase):
    def test_creates_a_simulation_object(self):
        sim_obj = api().add_simulation("Jelly")

        self.assertEqual(sim_obj.name, "Jelly")
        self.assertTrue(sim_obj.squishy_volumes.is_simulation)
        self.assertEqual(api().simulations(), [sim_obj])

    def test_is_hidden_in_every_view_layer_that_contains_it(self):
        scene = bpy.context.scene
        second_layer = scene.view_layers.new("Second")
        excluding_layer = scene.view_layers.new("Excluding")
        collection = bpy.data.collections.new("Simulations")
        scene.collection.children.link(collection)
        excluding_layer.layer_collection.children["Simulations"].exclude = True
        active_layer = bpy.context.view_layer
        active_layer.active_layer_collection = active_layer.layer_collection.children[
            "Simulations"
        ]

        sim_obj = api().add_simulation()

        self.assertTrue(sim_obj.hide_get(view_layer=active_layer))
        self.assertTrue(sim_obj.hide_get(view_layer=second_layer))
        self.assertNotIn(sim_obj.name, excluding_layer.objects)

    def test_keyframed_settings_still_animate(self):
        sim_obj = api().add_simulation()
        sim_props = sim_obj.squishy_volumes
        for frame, gravity in ((1, -10.0), (2, 10.0)):
            sim_props.gravity = (0.0, 0.0, gravity)
            sim_obj.keyframe_insert("squishy_volumes.gravity", frame=frame)

        for frame, gravity in ((1, -10.0), (2, 10.0)):
            bpy.context.scene.frame_set(frame)
            self.assertAlmostEqual(sim_props.gravity[2], gravity)

    def test_objects_store_the_version_across_reopening(self):
        sim_obj = api().add_simulation("Jelly")
        cube = add_mesh_object("Cube")
        add_mesh_object("Unused")
        api().add_input(sim_obj, cube)
        api().add_output(cube)
        bpy.ops.wm.save_mainfile()
        bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)

        version = addon().bridge.build_info()["wrapper"]["crate_info"]["version"]
        stored = {obj.name: obj.squishy_volumes.version for obj in bpy.data.objects}
        self.assertEqual(
            stored,
            {
                "Jelly": version,
                "Cube": version,
                "Cube - Output": version,
                "Unused": "",
            },
        )

    def test_survives_saving_and_reopening(self):
        api().add_simulation("Jelly")
        bpy.ops.wm.save_mainfile()
        bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)
        self.assertEqual([obj.name for obj in api().simulations()], ["Jelly"])

    def test_starts_recording_at_the_scene_start(self):
        bpy.context.scene.frame_start = 11

        sim_obj = api().add_simulation()

        sim_props = sim_obj.squishy_volumes
        self.assertEqual(
            (sim_props.capture_start_frame, sim_props.capture_end_frame), (11, 11)
        )
        self.assertEqual(marker_frames(sim_obj), [11, 11])

    def test_cache_file_lies_in_the_given_directory(self):
        sim_obj = api().add_simulation(directory="//jelly_cache/")

        [cache_file] = api().output_cache_files(sim_obj)
        cache_path = bpy.path.abspath(cache_file.filepath)
        self.assertEqual(Path(cache_path).parent, self.work_dir / "jelly_cache")

    def test_does_not_write_to_the_cache_directory(self):
        sim_obj = api().add_simulation()

        self.assertFalse(cache_directory(sim_obj).exists())

    def test_two_simulations_get_different_directories(self):
        first = api().add_simulation()
        second = api().add_simulation()

        self.assertNotEqual(
            first.squishy_volumes.directory, second.squishy_volumes.directory
        )


class FindSimulationTest(AddonTestCase):
    def test_finds_by_session_uid(self):
        sim_obj = api().add_simulation()

        self.assertEqual(api().find_simulation(sim_obj.session_uid), sim_obj)

    def test_unknown_session_uid_raises(self):
        api().add_simulation()

        with self.assertRaises(api().SimulationNotFound):
            api().find_simulation(0)


class ApiErrorsTest(AddonTestCase):
    def exported_errors(self) -> list[type]:
        exported = [getattr(api(), name) for name in api().__all__]
        return [
            value
            for value in exported
            if isinstance(value, type) and issubclass(value, BaseException)
        ]

    def test_every_exported_error_is_a_squishy_volumes_error(self):
        errors = self.exported_errors()

        self.assertIn(api().SimulationNotFound, errors)
        self.assertTrue(issubclass(api().SquishyVolumesError, RuntimeError))
        for error in errors:
            with self.subTest(error=error.__name__):
                self.assertTrue(issubclass(error, api().SquishyVolumesError))


class CloneSimulationTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.source = api().add_simulation("Source")
        source_props = self.source.squishy_volumes
        source_props.grid_node_size = 0.3
        source_props.time_step = 0.002
        source_props.bake_frames = 7
        source_props.gravity = (0.0, 0.0, -1.0)
        for marker, frame in zip(
            bpy.context.scene.timeline_markers, (5, 20), strict=True
        ):
            marker.frame = frame
        self.source_input = add_mesh_object("Ball")
        make_input(self.source_input, self.source)

    def test_copies_the_settings(self):
        clone = api().clone_simulation(self.source)

        clone_props = clone.squishy_volumes
        self.assertAlmostEqual(clone_props.grid_node_size, 0.3)
        self.assertAlmostEqual(clone_props.time_step, 0.002)
        self.assertEqual(clone_props.bake_frames, 7)
        self.assertEqual(tuple(clone_props.gravity), (0.0, 0.0, -1.0))

    def test_gets_its_own_identity_and_cache(self):
        clone = api().clone_simulation(self.source)

        self.assertNotEqual(
            clone.squishy_volumes.directory, self.source.squishy_volumes.directory
        )
        self.assertFalse(
            set(api().output_cache_files(clone))
            & set(api().output_cache_files(self.source))
        )

    def test_records_the_same_frames(self):
        clone = api().clone_simulation(self.source)

        self.assertEqual(marker_frames(clone), [5, 20])
        clone_props = clone.squishy_volumes
        self.assertEqual(
            (clone_props.capture_start_frame, clone_props.capture_end_frame), (5, 20)
        )

    def test_copies_the_inputs_next_to_the_originals(self):
        clone = api().clone_simulation(self.source)

        [clone_input] = api().input_objects(clone)
        self.assertNotEqual(clone_input, self.source_input)
        self.assertEqual(
            list(clone_input.users_collection), list(self.source_input.users_collection)
        )
        self.assertEqual(api().input_objects(self.source), [self.source_input])

    def test_copies_the_outputs_to_read_the_clone_cache(self):
        api().add_input(self.source, self.source_input)
        source_output = api().add_output(self.source_input)

        clone = api().clone_simulation(self.source)

        [clone_input] = api().input_objects(clone)
        [clone_output] = [
            obj
            for obj in bpy.data.objects
            if any(
                modifier.type == "MESH_SEQUENCE_CACHE"
                and modifier.cache_file in api().output_cache_files(clone)
                for modifier in obj.modifiers
            )
        ]
        self.assertNotEqual(clone_output, source_output)
        load_output = clone_output.modifiers["Squishy Volumes Load Output"]
        self.assertEqual(load_output.object_path, f"/{clone_input.name}")
        source_load = source_output.modifiers["Squishy Volumes Load Output"]
        self.assertEqual(
            [source_load.cache_file], api().output_cache_files(self.source)
        )


class RemoveSimulationTest(AddonTestCase):
    def test_releases_the_inputs_and_markers(self):
        sim_obj = api().add_simulation("Doomed")
        input_obj = add_mesh_object("Ball")
        make_input(input_obj, sim_obj)

        api().remove_simulation(sim_obj)

        self.assertEqual(api().simulations(), [])
        self.assertIsNone(input_obj.squishy_volumes.simulation)
        self.assertEqual(len(bpy.context.scene.timeline_markers), 0)


class ReloadTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        bpy.ops.scene.squishy_volumes_add_example_simulation(
            startup_choice="Boing Block"
        )
        [self.sim_obj] = api().simulations()
        simulation_handle(self.sim_obj).drop()

    def test_reload_opens_the_recorded_cache(self):
        api().reload(self.sim_obj)

        sim_handle = simulation_handle(self.sim_obj)
        self.assertIsNotNone(sim_handle)
        self.assertGreater(sim_handle.input_header()["total_particles"], 0)

    def test_reload_all_opens_only_unloaded_caches(self):
        self.assertEqual(api().reload_all(), [self.sim_obj])
        self.assertIsNotNone(simulation_handle(self.sim_obj))
        self.assertEqual(api().reload_all(), [])

    def test_reload_without_a_cache_raises(self):
        empty = api().add_simulation()

        with self.assertRaises(RuntimeError):
            api().reload(empty)


class SimulationOperatorTest(AddonTestCase):
    def test_add_selects_the_new_simulation(self):
        bpy.ops.scene.squishy_volumes_add_simulation(sim_name="Jelly")

        [sim_obj] = api().simulations()
        self.assertEqual(sim_obj.name, "Jelly")
        self.assertEqual(bpy.context.scene.squishy_volumes.selected_simulation, sim_obj)

    def test_clone_selects_the_clone(self):
        source = api().add_simulation("Source")

        bpy.ops.scene.squishy_volumes_clone_simulation(session_uid=source.session_uid)

        [clone] = [sim_obj for sim_obj in api().simulations() if sim_obj != source]
        self.assertEqual(bpy.context.scene.squishy_volumes.selected_simulation, clone)

    def test_errors_raise_in_scripts(self):
        with self.assertRaisesRegex(RuntimeError, "no simulation"):
            bpy.ops.scene.squishy_volumes_remove_simulation(session_uid=0)

    def test_reload_error_raises_in_scripts(self):
        sim_obj = api().add_simulation()

        with self.assertRaises(RuntimeError):
            bpy.ops.scene.squishy_volumes_reload(session_uid=sim_obj.session_uid)
