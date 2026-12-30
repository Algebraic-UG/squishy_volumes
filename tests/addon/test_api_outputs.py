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

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy

from .support import (
    AddonTestCase,
    api,
    cache_directory,
    device,
    simulation_handle,
    versioned,
)

BAKE_TIMEOUT_SEC = 120
LOAD_OUTPUT = "Squishy Volumes Load Output"
SHOWN_FRAMES_SCRIPT = f"""
import json
import bpy

outputs = [obj for obj in bpy.data.objects if "{LOAD_OUTPUT}" in obj.modifiers]
shown = {{}}
for scene_frame in (4, 5):
    bpy.context.scene.frame_set(scene_frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown[scene_frame] = {{
        obj.name: [
            obj.modifiers["{LOAD_OUTPUT}"].cache_file.frame,
            [
                modifier.node_group.name
                for modifier in obj.modifiers
                if modifier.type == "NODES"
                and modifier.node_group is not None
                and modifier.node_group.library is None
            ],
            len(obj.evaluated_get(depsgraph).data.points),
        ]
        for obj in outputs
    }}
print("SHOWN_FRAMES" + json.dumps(shown))
"""


def save_as(path: Path, **kwargs):
    path.parent.mkdir()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), **kwargs)


def add_cube() -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=2)
    return bpy.context.active_object


def loaded_cache_file(output_obj: bpy.types.Object) -> bpy.types.CacheFile:
    return output_obj.modifiers[LOAD_OUTPUT].cache_file


def shown_frame(output_obj: bpy.types.Object, scene_frame: int) -> float:
    bpy.context.scene.frame_set(scene_frame)
    return loaded_cache_file(output_obj).frame


class OutputTestCase(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.sim_obj = api().add_simulation("Jelly")
        self.cube = add_cube()
        api().add_input(self.sim_obj, self.cube)
        self.sequence = api().add_output(self.cube)

    def record_from(self, start: int):
        api().set_capture_range(self.sim_obj, start, start + 1)
        api().record_input(self.sim_obj)


class OutputFramesTest(OutputTestCase):
    def setUp(self):
        super().setUp()
        self.delayed = api().add_output(self.cube, offset=-2)
        self.still = api().add_output(self.cube, still=True, offset=3)
        self.record_from(4)

    def assert_frames_follow_the_start(self, start: int):
        self.assertEqual(shown_frame(self.sequence, start + 5), 5)
        self.assertEqual(shown_frame(self.delayed, start + 5), 3)
        self.assertEqual(shown_frame(self.still, start + 5), 3)
        self.assertEqual(shown_frame(self.still, start + 9), 3)

    def test_recording_from_another_start_moves_every_output(self):
        self.assert_frames_follow_the_start(4)

        self.record_from(10)

        self.assert_frames_follow_the_start(10)

    def test_a_reload_lines_up_every_output(self):
        directory = self.sim_obj.squishy_volumes.directory
        simulation_handle(self.sim_obj).drop()
        api().remove_simulation(self.sim_obj)
        self.sim_obj = api().add_simulation("Reloaded")
        self.sim_obj.squishy_volumes.directory = directory
        api().add_input(self.sim_obj, self.cube, default_generation=False)
        self.delayed = api().add_output(self.cube, offset=-2)
        self.still = api().add_output(self.cube, still=True, offset=3)
        self.sequence = api().add_output(self.cube)

        api().reload(self.sim_obj)

        self.assert_frames_follow_the_start(4)


class OutputCacheFilesTest(OutputTestCase):
    def test_outputs_with_the_same_timing_share_a_cache_file(self):
        first = api().add_output(self.cube, still=True, offset=3)
        second = api().add_output(self.cube, still=True, offset=3)
        other = api().add_output(self.cube, still=True, offset=4)
        delayed = api().add_output(self.cube, offset=3)

        self.assertEqual(loaded_cache_file(first), loaded_cache_file(second))
        self.assertNotEqual(loaded_cache_file(first), loaded_cache_file(other))
        self.assertNotEqual(loaded_cache_file(first), loaded_cache_file(delayed))
        self.assertEqual(len(api().output_cache_files(self.sim_obj)), 4)

    def test_outputs_load_the_cache_of_their_inputs_simulation(self):
        other = api().add_simulation("Other")
        ball = add_cube()
        api().add_input(other, ball)

        output = api().add_output(ball)

        self.assertIn(loaded_cache_file(output), api().output_cache_files(other))

    def test_a_new_directory_moves_every_cache_file(self):
        api().add_output(self.cube, still=True, offset=3)

        self.sim_obj.squishy_volumes.directory = "//moved/"

        for cache_file in api().output_cache_files(self.sim_obj):
            cache_path = Path(bpy.path.abspath(cache_file.filepath))
            self.assertEqual(cache_path.parent, cache_directory(self.sim_obj))
            self.assertEqual(cache_path.parent, self.work_dir / "moved")

    def test_a_clone_loads_its_own_cache_with_the_same_timing(self):
        still = api().add_output(self.cube, still=True, offset=3)
        source_cache_file = loaded_cache_file(still)

        clone = api().clone_simulation(self.sim_obj)

        [clone_input] = api().input_objects(clone)
        clone_outputs = api().output_objects(clone, clone_input)
        self.assertEqual(len(clone_outputs), 2)
        clone_cache_files = {loaded_cache_file(obj) for obj in clone_outputs}
        self.assertEqual(clone_cache_files, set(api().output_cache_files(clone)))
        self.assertEqual(
            sorted(
                (cache_file.squishy_volumes.kind, cache_file.squishy_volumes.offset)
                for cache_file in clone_cache_files
            ),
            [("SEQUENCE", 0), ("STILL", 3)],
        )
        self.assertEqual(loaded_cache_file(still), source_cache_file)

    def test_unused_cache_files_can_be_purged_after_saving(self):
        still = api().add_output(self.cube, still=True, offset=3)
        still_name = loaded_cache_file(still).name

        bpy.data.objects.remove(still)
        bpy.ops.wm.save_mainfile()
        bpy.data.orphans_purge(do_recursive=True)

        remaining = [cache_file.name for cache_file in bpy.data.cache_files]
        self.assertNotIn(still_name, remaining)
        self.assertEqual(len(api().output_cache_files(self.sim_obj)), 1)

    def test_colliders_get_no_outputs(self):
        plane = add_cube()
        api().add_input(self.sim_obj, plane, api().COLLIDER)

        with self.assertRaises(api().InvalidInput):
            api().add_output(plane)


class SavedElsewhereTest(OutputTestCase):
    def setUp(self):
        super().setUp()
        api().add_output(self.cube, still=True, offset=3)
        self.record_from(1)
        self.elsewhere = self.work_dir / "elsewhere" / "test.blend"

    def assert_outputs_load_from_next_to(self, blend_file: Path):
        [sim_obj] = api().simulations()
        cache_files = api().output_cache_files(sim_obj)
        self.assertEqual(len(cache_files), 2)
        for cache_file in cache_files:
            cache_path = Path(bpy.path.abspath(cache_file.filepath))
            self.assertEqual(cache_path.parent, cache_directory(sim_obj))
            self.assertEqual(cache_path.parent.parent, blend_file.parent)

    def test_outputs_follow_the_saved_file(self):
        save_as(self.elsewhere)

        self.assert_outputs_load_from_next_to(self.elsewhere)

    def test_outputs_of_a_saved_copy_follow_the_copy(self):
        original = Path(bpy.data.filepath)

        save_as(self.elsewhere, copy=True)

        self.assert_outputs_load_from_next_to(original)
        bpy.ops.wm.open_mainfile(filepath=str(self.elsewhere))
        self.assert_outputs_load_from_next_to(self.elsewhere)

    def test_only_moving_the_file_unloads_the_simulation(self):
        bpy.ops.wm.save_mainfile()
        self.assertIsNotNone(simulation_handle(self.sim_obj))

        save_as(self.elsewhere)

        self.assertIsNone(simulation_handle(self.sim_obj))


def without_the_addon(blend_file: Path) -> list[str]:
    if bpy.app.binary_path:
        return [
            bpy.app.binary_path,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            str(blend_file),
            "--python-expr",
            SHOWN_FRAMES_SCRIPT,
        ]
    open_file = (
        "import bpy\n"
        f"bpy.ops.wm.open_mainfile(filepath={str(blend_file)!r}, use_scripts=False)\n"
    )
    return [sys.executable, "-c", open_file + SHOWN_FRAMES_SCRIPT]


def shown_frames_without_the_addon(blend_file: Path) -> dict:
    with tempfile.TemporaryDirectory() as empty_user_resources:
        completed = subprocess.run(
            without_the_addon(blend_file),
            env={**os.environ, "BLENDER_USER_RESOURCES": empty_user_resources},
            capture_output=True,
            text=True,
            check=True,
        )
    [line] = [
        line
        for line in completed.stdout.splitlines()
        if line.startswith("SHOWN_FRAMES")
    ]
    return json.loads(line.removeprefix("SHOWN_FRAMES"))


class WithoutTheAddonTest(OutputTestCase):
    def test_saved_outputs_show_their_frames_without_the_addon(self):
        sim_props = self.sim_obj.squishy_volumes
        sim_props.compute_device = device()
        sim_props.max_giga_bytes_on_disk = 1.0
        still = api().add_output(self.cube, still=True, offset=1)
        self.record_from(3)
        api().bake(self.sim_obj, bake_frames=3)
        api().wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)
        points = simulation_handle(self.sim_obj).input_header()["total_particles"]
        visualization = [versioned("Squishy Volumes Visualize Particles")]
        bpy.ops.wm.save_mainfile()

        shown = shown_frames_without_the_addon(Path(bpy.data.filepath))

        self.assertEqual(
            shown,
            {
                "4": {
                    self.sequence.name: [1.0, visualization, points],
                    still.name: [1.0, visualization, points],
                },
                "5": {
                    self.sequence.name: [2.0, visualization, points],
                    still.name: [1.0, visualization, points],
                },
            },
        )


class AddOutputOperatorTest(OutputTestCase):
    def test_adds_a_still_output(self):
        bpy.ops.object.squishy_volumes_add_output(
            session_uid=self.sim_obj.session_uid,
            name=self.cube.name,
            kind="STILL",
            offset=3,
        )

        [still] = [
            obj
            for obj in api().output_objects(self.sim_obj, self.cube)
            if obj != self.sequence
        ]
        props = loaded_cache_file(still).squishy_volumes
        self.assertEqual((props.kind, props.offset), ("STILL", 3))
