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

import unittest
from pathlib import Path

import bpy

from .support import AddonTestCase, addon, api, device, video_dir, video_preset

BAKE_TIMEOUT_SEC = 1800
MAX_SIDE_BY_SIDE_WIDTH = 1920
MIN_VISIBLE_DIFFERENCE = 0.2


def rendered_video(prefix: Path) -> Path:
    [video] = prefix.parent.glob(f"{prefix.name}*.mp4")
    return video


def compose_grid(
    videos: list[list[Path]],
    column_labels: list[str],
    row_labels: list[str],
    prefix: Path,
):
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    editor = scene.sequence_editor_create()
    rows = len(videos)
    columns = len(column_labels)
    movies = [
        [
            editor.strips.new_movie(
                video.stem,
                str(video),
                channel=row * columns + column + 1,
                frame_start=1,
            )
            for column, video in enumerate(row_videos)
        ]
        for row, row_videos in enumerate(videos)
    ]
    width = movies[0][0].elements[0].orig_width
    height = movies[0][0].elements[0].orig_height
    duration = max(movie.duration for row in movies for movie in row)
    for row, row_movies in enumerate(movies):
        for column, movie in enumerate(row_movies):
            movie.blend_type = "ALPHA_OVER"
            movie.transform.offset_x = (column - (columns - 1) / 2) * width
            movie.transform.offset_y = ((rows - 1) / 2 - row) * height
    labels = [
        (label, ((column + 0.5) / columns, 1 - 0.08 / rows), "CENTER")
        for column, label in enumerate(column_labels)
    ] + [
        (label, (0.01, (rows - row - 0.92) / rows), "LEFT")
        for row, label in enumerate(row_labels)
        if label
    ]
    for index, (label, location, anchor_x) in enumerate(labels):
        text = editor.strips.new_effect(
            label,
            "TEXT",
            channel=rows * columns + index + 1,
            frame_start=1,
            length=duration,
        )
        text.text = label
        text.font_size = height // 12
        text.location = location
        text.anchor_x = anchor_x

    render = scene.render
    render.resolution_x, render.resolution_y = width * columns, height * rows
    render.resolution_percentage = min(
        100, 100 * MAX_SIDE_BY_SIDE_WIDTH // (width * columns)
    )
    scene.frame_start = 1
    scene.frame_end = duration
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
    variants: tuple[tuple[str, dict], ...] = (("", {}),)

    def bake_and_render(self, value: float, variant: str, options: dict, prefix: Path):
        bpy.ops.wm.read_homefile(use_empty=True)
        name = " ".join(filter(None, (self.parameter, variant, str(value))))
        bpy.ops.wm.save_as_mainfile(filepath=str(self.work_dir / f"{name}.blend"))
        sim_obj = addon().example.setup_example_simulation(
            bpy.context, self.example, value, **options
        )
        sim_obj.squishy_volumes.compute_device = device()
        api().record_input(sim_obj)
        frames = min(
            sim_obj.squishy_volumes.bake_frames,
            api().RENDER_PRESETS[video_preset()].max_frames,
        )
        api().bake(sim_obj, bake_frames=frames)
        self.assertEqual(
            api().wait_until_baked(sim_obj, timeout_sec=BAKE_TIMEOUT_SEC), frames
        )
        self.assertEqual(api().bake_errors(sim_obj), [])
        camera = bpy.data.objects[f"{sim_obj.name} Camera"]
        api().set_up_render(
            sim_obj, video_preset(), camera=camera, filepath=str(prefix)
        )
        bpy.ops.render.render(animation=True)

    def render_sweep(self):
        directory = video_dir()
        sweep_directory = directory / self.parameter
        sweep_directory.mkdir(parents=True, exist_ok=True)
        videos = []
        for variant, options in self.variants:
            row = []
            for value in self.values:
                stem = "_".join(filter(None, (variant.lower(), f"{value:g}")))
                prefix = sweep_directory / f"{stem}_"
                self.bake_and_render(value, variant, options, prefix)
                row.append(rendered_video(prefix))
            videos.append(row)
        prefix = directory / f"{self.parameter}_"
        column_labels = [f"{self.example} {value:g}" for value in self.values]
        row_labels = [variant for variant, _ in self.variants]
        compose_grid(videos, column_labels, row_labels, prefix)
        self.assertTrue(rendered_video(prefix).stat().st_size)


class YoungsModulusVideoTest(ParameterVideoTestCase):
    example = "Young's Modulus"
    parameter = "youngs_modulus"
    values = (0.01, 0.1, 1.0, 10.0)

    def test_parameter_videos_youngs_modulus(self):
        self.render_sweep()


class PoissonsRatioVideoTest(ParameterVideoTestCase):
    example = "Poisson's Ratio"
    parameter = "poissons_ratio"
    values = (0.0, 0.3, 0.45)

    def test_parameter_videos_poisson(self):
        self.render_sweep()


class DensityVideoTest(ParameterVideoTestCase):
    example = "Density"
    parameter = "density"
    values = (0.01, 1.0, 10.0)

    def test_parameter_videos_density(self):
        self.render_sweep()


class FrictionVideoTest(ParameterVideoTestCase):
    example = "Friction"
    parameter = "friction"
    values = (0.0, 0.3, 1.0)

    def test_parameter_videos_friction(self):
        self.render_sweep()


class GridNodeSizeVideoTest(ParameterVideoTestCase):
    example = "Grid Node Size"
    parameter = "grid_node_size"
    values = (0.5, 0.2, 0.1)

    def test_parameter_videos_grid_node_size(self):
        self.render_sweep()


class FramesPerSecondVideoTest(ParameterVideoTestCase):
    example = "Frames per Second"
    parameter = "frames_per_second"
    values = (6, 24, 240)

    def test_parameter_videos_frames_per_second(self):
        self.render_sweep()


class GravityVideoTest(ParameterVideoTestCase):
    example = "Gravity"
    parameter = "gravity"

    def test_parameter_videos_gravity(self):
        prefix = video_dir() / f"{self.parameter}_"
        self.bake_and_render(None, "", {}, prefix)
        self.assertTrue(rendered_video(prefix).stat().st_size)


class SimulationScaleVideoTest(ParameterVideoTestCase):
    example = "Simulation Scale"
    parameter = "simulation_scale"
    values = (0.5, 1.0, 2.0)
    variants = (("Geometry", {"geometric": True}), ("Parameter", {}))

    def test_parameter_videos_simulation_scale(self):
        self.render_sweep()


class DampingVideoTest(ParameterVideoTestCase):
    example = "Damping"
    parameter = "damping"
    values = (0.0, 1.0, 10.0)

    def setUp(self):
        super().setUp()
        self.preferences = addon().get_preferences.get_preferences()
        self.allowed_scaled_input = self.preferences.allow_scaled_input

    def tearDown(self):
        self.preferences.allow_scaled_input = self.allowed_scaled_input
        super().tearDown()

    def test_parameter_videos_damping(self):
        self.render_sweep()
