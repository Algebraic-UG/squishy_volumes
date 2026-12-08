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

import itertools
import unittest
from pathlib import Path

import bpy
from mathutils import Vector

from .support import AddonTestCase, addon, api, device, video_dir, video_preset

BAKE_TIMEOUT_SEC = 1800
MAX_SIDE_BY_SIDE_WIDTH = 1920
MIN_VISIBLE_DIFFERENCE = 0.2


def extents(obj: bpy.types.Object) -> Vector:
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    corners = [
        evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box
    ]
    return Vector(
        [
            max(corner[axis] for corner in corners)
            - min(corner[axis] for corner in corners)
            for axis in range(3)
        ]
    )


def particle_extents_per_frame(output_obj: bpy.types.Object) -> list[Vector]:
    visualization = output_obj.modifiers["Squishy Volumes Output"]
    visualization.show_viewport = False
    scene = bpy.context.scene
    shapes = []
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        shapes.append(extents(output_obj))
    visualization.show_viewport = True
    return shapes


def most_compressed(shapes: list[Vector], axis: int) -> Vector:
    return min(shapes, key=lambda shape: shape[axis])


def rendered_video(prefix: Path) -> Path:
    [video] = prefix.parent.glob(f"{prefix.name}*.mp4")
    return video


def compose_side_by_side(videos: list[Path], labels: list[str], prefix: Path):
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    editor = scene.sequence_editor_create()
    movies = [
        editor.strips.new_movie(
            video.stem, str(video), channel=index + 1, frame_start=1
        )
        for index, video in enumerate(videos)
    ]
    width = movies[0].elements[0].orig_width
    height = movies[0].elements[0].orig_height
    count = len(movies)
    for index, (movie, label) in enumerate(zip(movies, labels, strict=True)):
        movie.blend_type = "ALPHA_OVER"
        movie.transform.offset_x = (index - (count - 1) / 2) * width
        text = editor.strips.new_effect(
            label,
            "TEXT",
            channel=count + index + 1,
            frame_start=1,
            length=movie.duration,
        )
        text.text = label
        text.font_size = height // 12
        text.location = ((index + 0.5) / count, 0.92)

    render = scene.render
    render.resolution_x, render.resolution_y = width * count, height
    render.resolution_percentage = min(
        100, 100 * MAX_SIDE_BY_SIDE_WIDTH // (width * count)
    )
    scene.frame_start = 1
    scene.frame_end = max(movie.duration for movie in movies)
    render.use_sequencer = True
    render.image_settings.media_type = "VIDEO"
    render.ffmpeg.format = "MPEG4"
    render.ffmpeg.codec = "H264"
    render.ffmpeg.constant_rate_factor = "HIGH"
    render.ffmpeg.audio_codec = "NONE"
    render.filepath = str(prefix)
    bpy.ops.render.render(animation=True)


@unittest.skipUnless(video_dir(), "renders only with --video-dir")
class ParameterVideoTestCase(AddonTestCase):
    example = ""
    parameter = ""
    values = ()

    def bake_and_render(self, value: float, prefix: Path) -> list[Vector]:
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.ops.wm.save_as_mainfile(
            filepath=str(self.work_dir / f"{self.parameter} {value}.blend")
        )
        sim_obj = addon().example.setup_example_simulation(
            bpy.context, self.example, value
        )
        sim_obj.squishy_volumes.compute_device = device()
        api().record_input(sim_obj)
        frames = api().RENDER_PRESETS[video_preset()].max_frames
        api().bake(sim_obj, bake_frames=frames)
        self.assertEqual(
            api().wait_until_baked(sim_obj, timeout_sec=BAKE_TIMEOUT_SEC), frames
        )
        self.assertEqual(api().bake_errors(sim_obj), [])
        camera = bpy.data.objects[f"{sim_obj.name} Camera"]
        api().set_up_render(
            sim_obj, video_preset(), camera=camera, filepath=str(prefix)
        )
        shapes = particle_extents_per_frame(bpy.data.objects["Cube - Output"])
        bpy.ops.render.render(animation=True)
        return shapes

    def render_sweep(self) -> list[list[Vector]]:
        directory = video_dir() / "parameters"
        sweep_directory = directory / self.parameter
        sweep_directory.mkdir(parents=True, exist_ok=True)
        shapes = []
        videos = []
        for value in self.values:
            prefix = sweep_directory / f"{value:g}_"
            shapes.append(self.bake_and_render(value, prefix))
            videos.append(rendered_video(prefix))
        prefix = directory / f"{self.parameter}_"
        labels = [f"{self.example} {value:g}" for value in self.values]
        compose_side_by_side(videos, labels, prefix)
        self.assertTrue(rendered_video(prefix).stat().st_size)
        return shapes

    def assert_visibly_increasing(self, lengths: list[float]):
        for smaller, larger in itertools.pairwise(lengths):
            self.assertLess(smaller + MIN_VISIBLE_DIFFERENCE, larger, lengths)


class YoungsModulusVideoTest(ParameterVideoTestCase):
    example = "Young's Modulus"
    parameter = "youngs_modulus"
    values = (2500.0, 10000.0, 40000.0)

    def test_stiffer_cubes_squash_less(self):
        shapes = self.render_sweep()

        self.assert_visibly_increasing(
            [most_compressed(frames, axis=2).z for frames in shapes]
        )


class PoissonsRatioVideoTest(ParameterVideoTestCase):
    example = "Poisson's Ratio"
    parameter = "poissons_ratio"
    values = (0.0, 0.3, 0.45)

    def test_higher_ratios_bulge_more_when_squashed(self):
        shapes = self.render_sweep()

        self.assert_visibly_increasing(
            [most_compressed(frames, axis=0).z for frames in shapes]
        )
