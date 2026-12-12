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

import colorsys
import sys
import time
from typing import ClassVar
from unittest import mock

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from .support import (
    AddonTestCase,
    addon,
    device,
    input_objects,
    simulation_handle,
    simulation_objects,
)

BAKE_TIMEOUT_SEC = 300


def modifiers_with_input(obj: bpy.types.Object, socket_name: str):
    return [
        modifier
        for modifier in obj.modifiers
        if modifier.type == "NODES"
        and socket_name in modifier.node_group.interface.items_tree
    ]


def particle_values(obj: bpy.types.Object, name: str) -> list[float]:
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    attribute = evaluated.data.attributes[name].data
    values = [0.0] * len(attribute)
    attribute.foreach_get("value", values)
    return values


def generator_input(obj: bpy.types.Object, socket_name: str):
    [generator] = modifiers_with_input(obj, socket_name)
    identifier = generator.node_group.interface.items_tree[socket_name].identifier
    return getattr(generator.properties.inputs, identifier).value


class ExampleTestCase(AddonTestCase):
    example = ""
    parameters: ClassVar[dict[str, float]] = {}

    def setUp(self):
        super().setUp()
        self.user_camera = bpy.data.objects.new(
            "User Camera", bpy.data.cameras.new("User Camera")
        )
        bpy.context.scene.collection.objects.link(self.user_camera)
        bpy.context.scene.camera = self.user_camera
        bpy.ops.scene.squishy_volumes_add_example_simulation(
            startup_choice=self.example, **self.parameters
        )
        [self.sim_obj] = simulation_objects()
        self.baking_after_setup = addon().api.is_baking(self.sim_obj)
        self.baked_after_setup = addon().api.baked_frames(self.sim_obj)

    def tearDown(self):
        addon().api.pause_bake(self.sim_obj)
        addon().api.wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)
        super().tearDown()

    def rebake_on_cpu(self, frames: int) -> int:
        api = addon().api
        deadline = time.monotonic() + BAKE_TIMEOUT_SEC
        while api.baked_frames(self.sim_obj) < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        api.pause_bake(self.sim_obj)
        api.wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)
        self.sim_obj.squishy_volumes.compute_device = device()
        api.bake(self.sim_obj, from_frame=0, bake_frames=frames)
        return api.wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)

    def assert_started_baking(self):
        self.assertTrue(self.baking_after_setup or self.baked_after_setup > 0)


class StagingTests:
    def example_collection(self) -> bpy.types.Collection:
        return bpy.data.collections[self.sim_obj.name]

    def staged_objects(self, object_type: str) -> list[bpy.types.Object]:
        return [
            obj for obj in self.example_collection().objects if obj.type == object_type
        ]

    def test_keeps_everything_in_its_own_collection(self):
        collection = self.example_collection()
        self.assertIn(collection, list(bpy.context.scene.collection.children))
        outputs = [obj for obj in bpy.data.objects if obj.type == "POINTCLOUD"]
        self.assertNotEqual(outputs, [])
        for obj in [*input_objects(self.sim_obj), *outputs]:
            self.assertEqual(list(obj.users_collection), [collection], obj.name)
        self.assertEqual(list(bpy.context.scene.collection.objects), [self.user_camera])

    def inputs_of_type(self, input_type: str) -> list[bpy.types.Object]:
        return [
            obj
            for obj in input_objects(self.sim_obj)
            if obj.squishy_volumes.input_type == input_type
        ]

    def outputs_by_input(self) -> dict[bpy.types.Object, bpy.types.Object]:
        return {
            obj: bpy.data.objects[f"{obj.name} - Output"]
            for obj in self.inputs_of_type("Particles")
        }

    def assert_camera_sees(self, objects: list[bpy.types.Object]):
        [camera] = self.staged_objects("CAMERA")
        scene = bpy.context.scene
        for obj in objects:
            for corner in obj.bound_box:
                view = world_to_camera_view(
                    scene, camera, obj.matrix_world @ Vector(corner)
                )
                self.assertTrue(0.0 <= view.x <= 1.0, obj.name)
                self.assertTrue(0.0 <= view.y <= 1.0, obj.name)
                self.assertGreater(view.z, 0.0, obj.name)

    def test_camera_sees_all_particle_inputs(self):
        bpy.context.scene.frame_set(bpy.context.scene.frame_start)

        self.assert_camera_sees(self.inputs_of_type("Particles"))

    def test_inputs_and_outputs_get_palette_materials(self):
        for input_type in ("Particles", "Collider"):
            for obj in self.inputs_of_type(input_type):
                self.assertIsNotNone(obj.material_slots[0].material, obj.name)
        for obj, output_obj in self.outputs_by_input().items():
            self.assertEqual(
                output_obj.material_slots[0].material,
                obj.material_slots[0].material,
            )

    def test_colors_are_distinct_within_each_input_type(self):
        for input_type in ("Particles", "Collider"):
            colors = [
                tuple(obj.material_slots[0].material.diffuse_color)
                for obj in self.inputs_of_type(input_type)
            ]
            self.assertEqual(len(set(colors)), len(colors), input_type)

    def test_adding_again_reuses_the_materials(self):
        materials = set(bpy.data.materials)

        bpy.ops.scene.squishy_volumes_add_example_simulation(
            startup_choice=self.example
        )

        self.assertEqual(set(bpy.data.materials), materials)
        particle_materials = self.input_materials("Particles")
        self.assertTrue(particle_materials.isdisjoint(self.input_materials("Collider")))
        for sim_obj in simulation_objects():
            if sim_obj != self.sim_obj:
                addon().api.pause_bake(sim_obj)
                addon().api.wait_until_baked(sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)

    def input_materials(self, input_type: str) -> set[bpy.types.Material]:
        return {
            obj.material_slots[0].material for obj in self.inputs_of_type(input_type)
        }

    def test_adds_a_light(self):
        self.assertGreaterEqual(len(self.staged_objects("LIGHT")), 1)

    def test_leaves_the_scene_camera_alone(self):
        self.assertEqual(bpy.context.scene.camera, self.user_camera)

    def test_starts_baking(self):
        self.assert_started_baking()

    def assert_records_particles_and_colliders(self):
        input_types = [
            obj.squishy_volumes.input_type for obj in input_objects(self.sim_obj)
        ]
        self.assertGreater(input_types.count("Particles"), 0)
        self.assertGreater(input_types.count("Collider"), 0)


class BoingBlockExampleTest(StagingTests, ExampleTestCase):
    example = "Boing Block"

    def test_records_particles_and_colliders(self):
        self.assert_records_particles_and_colliders()

    def test_rebake_provides_all_requested_frames(self):
        api = addon().api
        self.assertEqual(self.rebake_on_cpu(3), 3)

        sim_handle = simulation_handle(self.sim_obj)
        self.assertIsNone(sim_handle.last_error)
        self.assertEqual(api.bake_errors(self.sim_obj), [])
        stats = addon().util.read_stats(self.sim_obj.squishy_volumes.directory)
        self.assertEqual(sorted(stats), [0, 1, 2])


class MultiMaterialExampleTest(StagingTests, ExampleTestCase):
    example = "Multi Material"

    def generator_type(self, obj: bpy.types.Object) -> str:
        return generator_input(obj, "Type")

    def test_records_a_solid_a_fluid_and_a_collider(self):
        self.assert_records_particles_and_colliders()
        generator_types = [
            self.generator_type(obj) for obj in self.inputs_of_type("Particles")
        ]
        self.assertIn("Solid", generator_types)
        self.assertIn("Fluid", generator_types)


class PullApartExampleTest(StagingTests, ExampleTestCase):
    example = "Pull Apart"
    baked_frames = 12

    def particle_xs(self, frame: int) -> list[float]:
        output_obj = bpy.data.objects["Cube - Output"]
        output_obj.modifiers["Squishy Volumes Output"].show_viewport = False
        bpy.context.scene.frame_set(bpy.context.scene.frame_start + frame)
        evaluated = output_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [point.co.x for point in evaluated.data.points]

    def test_records_one_particle_input_with_two_goals(self):
        [particles] = input_objects(self.sim_obj)
        self.assertEqual(len(modifiers_with_input(particles, "Choose")), 2)

    def test_goals_pull_the_halves_apart(self):
        self.assertEqual(self.rebake_on_cpu(self.baked_frames), self.baked_frames)
        self.assertEqual(addon().api.bake_errors(self.sim_obj), [])

        start = self.particle_xs(0)
        end = self.particle_xs(self.baked_frames - 1)
        moves = {"right": [], "left": []}
        for x0, x1 in zip(start, end, strict=True):
            if abs(x0) > 0.5:
                moves["right" if x0 > 0 else "left"].append(x1 - x0)
        right = sum(moves["right"]) / len(moves["right"])
        left = sum(moves["left"]) / len(moves["left"])

        self.assertGreater(right, 0.15)
        self.assertLess(left, -0.15)


class BoingBlockVisualizationTest(ExampleTestCase):
    example = "Boing Block"

    def geometry_materials(self, geometry: bpy.types.GeometrySet) -> set:
        components = (geometry.mesh, geometry.pointcloud, geometry.curves)
        materials = {
            material
            for component in components
            if component is not None
            for material in component.materials
        }
        for reference in geometry.instance_references():
            materials |= self.geometry_materials(reference)
        return materials

    def evaluated_geometry(self, output_obj: bpy.types.Object) -> bpy.types.GeometrySet:
        evaluated = output_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return evaluated.evaluated_geometry()

    def original_materials(self, geometry: bpy.types.GeometrySet) -> set:
        materials = self.geometry_materials(geometry)
        return {material.original for material in materials if material is not None}

    def test_output_carries_its_material_in_every_display_mode(self):
        api = addon().api
        deadline = time.monotonic() + BAKE_TIMEOUT_SEC
        while api.baked_frames(self.sim_obj) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        api.pause_bake(self.sim_obj)
        api.wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)
        bpy.context.scene.frame_set(bpy.context.scene.frame_start + 1)
        output_obj = bpy.data.objects["Cube - Output"]
        material = output_obj.material_slots[0].material
        modifier = output_obj.modifiers["Squishy Volumes Output"]
        sockets = modifier.node_group.interface.items_tree

        for mode in ("Points", "Deformed Cubes", "Reconstructed"):
            with self.subTest(mode=mode):
                api.set_modifier_input(modifier, "Display As", mode)
                geometry = self.evaluated_geometry(output_obj)
                self.assertEqual(geometry.pointcloud is not None, mode == "Points")
                self.assertEqual(self.original_materials(geometry), {material})
        self.assertEqual(
            getattr(modifier.properties.inputs, sockets["Material"].identifier).value,
            material,
        )


class BenchmarkExampleTest(StagingTests, ExampleTestCase):
    example = "Benchmark"

    def test_camera_moves_down_to_the_landing_colliders(self):
        [camera] = self.staged_objects("CAMERA")
        scene = bpy.context.scene
        heights = {}
        for frame in (scene.frame_start, 30, 60):
            scene.frame_set(frame)
            heights[frame] = camera.matrix_world.translation.z
        self.assertLess(heights[60], heights[30])
        self.assertLess(heights[30], heights[scene.frame_start])

        scene.frame_set(60)

        landing = [
            obj for obj in self.inputs_of_type("Collider") if obj.dimensions.z > 0
        ]
        self.assertNotEqual(landing, [])
        self.assert_camera_sees(landing)

    def test_records_particles_and_colliders(self):
        self.assert_records_particles_and_colliders()


class YoungsModulusExampleTest(StagingTests, ExampleTestCase):
    example = "Young's Modulus"
    parameters: ClassVar[dict[str, float]] = {"youngs_modulus": 0.0025}

    def test_cube_gets_the_chosen_youngs_modulus(self):
        self.assertAlmostEqual(
            generator_input(bpy.data.objects["Cube"], "Young's Modulus"), 0.0025
        )

    def test_cube_particles_get_it_in_pascal(self):
        values = particle_values(bpy.data.objects["Cube"], "sv_youngs_modulus")

        self.assertTrue(values)
        for value in values:
            self.assertAlmostEqual(value, 2500.0, delta=0.01)

    def test_cube_particles_get_the_default_density_in_kg_per_cubic_metre(self):
        values = particle_values(bpy.data.objects["Cube"], "sv_density")

        self.assertTrue(values)
        for value in values:
            self.assertAlmostEqual(value, 1000.0, delta=0.001)


class PoissonsRatioExampleTest(StagingTests, ExampleTestCase):
    example = "Poisson's Ratio"
    parameters: ClassVar[dict[str, float]] = {"poissons_ratio": 0.45}

    def test_cube_gets_the_chosen_poissons_ratio(self):
        self.assertAlmostEqual(
            generator_input(bpy.data.objects["Cube"], "Poisson's Ratio"),
            0.45,
            places=6,
        )


class FrictionExampleTest(StagingTests, ExampleTestCase):
    example = "Friction"
    parameters: ClassVar[dict[str, float]] = {"friction": 0.7}

    def test_plane_gets_the_chosen_friction(self):
        self.assertAlmostEqual(
            generator_input(bpy.data.objects["Plane"], "Friction"), 0.7, places=6
        )


class GridNodeSizeExampleTest(StagingTests, ExampleTestCase):
    example = "Grid Node Size"
    parameters: ClassVar[dict[str, float]] = {"grid_node_size": 0.2}

    def test_simulation_gets_the_chosen_grid_node_size(self):
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.grid_node_size, 0.2)


class FramesPerSecondExampleTest(StagingTests, ExampleTestCase):
    example = "Frames per Second"
    parameters: ClassVar[dict[str, float]] = {"frames_per_second": 240}

    def test_simulation_gets_the_chosen_frames_per_second(self):
        self.assertEqual(self.sim_obj.squishy_volumes.frames_per_second, 240)


class GravityExampleTest(StagingTests, ExampleTestCase):
    example = "Gravity"

    def gravity_z(self, frame: int) -> float:
        bpy.context.scene.frame_set(frame)
        return self.sim_obj.squishy_volumes.gravity[2]

    def share_above_neck(self, frame: int) -> float:
        output_obj = bpy.data.objects["Sphere - Output"]
        output_obj.modifiers["Squishy Volumes Output"].show_viewport = False
        bpy.context.scene.frame_set(frame)
        evaluated = output_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        heights = [
            (output_obj.matrix_world @ point.co).z for point in evaluated.data.points
        ]
        return sum(height > 0.0 for height in heights) / len(heights)

    def test_gravity_flips_from_down_to_up(self):
        flip_frame = addon().example.gravity.FLIP_FRAME

        self.assertLess(self.gravity_z(flip_frame - 1), 0.0)
        self.assertGreater(self.gravity_z(flip_frame), 0.0)

    def test_workbench_renders_cull_back_faces(self):
        self.assertTrue(bpy.context.scene.display.shading.show_backface_culling)

    def test_hourglass_is_see_through_in_its_palette_color(self):
        hourglass = bpy.data.objects["Hourglass"]
        evaluated = hourglass.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.data
        [material] = {mesh.materials[face.material_index] for face in mesh.polygons}

        self.assertTrue(material.use_backface_culling)
        self.assertEqual(
            tuple(material.diffuse_color),
            tuple(hourglass.material_slots[0].material.diffuse_color),
        )

    def test_fluid_passes_the_neck_both_ways(self):
        flip_frame = addon().example.gravity.FLIP_FRAME
        frames = self.sim_obj.squishy_volumes.bake_frames
        self.assertEqual(self.rebake_on_cpu(frames), frames)
        self.assertEqual(addon().api.bake_errors(self.sim_obj), [])

        self.assertEqual(self.share_above_neck(1), 1.0)
        self.assertEqual(self.share_above_neck(flip_frame), 0.0)
        self.assertGreater(self.share_above_neck(frames), 0.8)


class GravityWithoutRenderCullingExampleTest(ExampleTestCase):
    example = "Gravity"
    parameters: ClassVar[dict[str, bool]] = {"render_culling": False}

    def test_leaves_workbench_renders_alone(self):
        self.assertFalse(bpy.context.scene.display.shading.show_backface_culling)


class SimulationScaleExampleTest(StagingTests, ExampleTestCase):
    example = "Simulation Scale"
    parameters: ClassVar[dict[str, float]] = {"simulation_scale": 2.0}

    def test_simulation_gets_the_chosen_simulation_scale(self):
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.simulation_scale, 2.0)
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.grid_node_size, 0.2)


class SimulationScaleGeometricExampleTest(StagingTests, ExampleTestCase):
    example = "Simulation Scale"
    parameters: ClassVar[dict[str, float]] = {
        "simulation_scale": 0.5,
        "geometric": True,
    }

    def test_scales_geometry_and_grid_node_size_instead(self):
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.simulation_scale, 1.0)
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.grid_node_size, 0.4)
        heights = [vertex.co.z for vertex in bpy.data.objects["Cube"].data.vertices]
        self.assertAlmostEqual(max(heights) - min(heights), 4.0)


class DampingExampleTest(StagingTests, ExampleTestCase):
    example = "Damping"
    parameters: ClassVar[dict[str, float]] = {"damping": 1.0}

    def setUp(self):
        self.preferences = addon().get_preferences.get_preferences()
        self.allowed_scaled_input = self.preferences.allow_scaled_input
        self.preferences.allow_scaled_input = False
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.preferences.allow_scaled_input = self.allowed_scaled_input

    def test_simulation_gets_the_chosen_damping_without_gravity(self):
        self.assertAlmostEqual(self.sim_obj.squishy_volumes.damping, 1.0)
        self.assertEqual(tuple(self.sim_obj.squishy_volumes.gravity), (0.0, 0.0, 0.0))

    def test_records_the_cube_with_its_scale(self):
        self.assertTrue(self.preferences.allow_scaled_input)
        self.assertEqual(tuple(bpy.data.objects["Cube"].scale), (1.0, 2.0, 1.0))
        self.assert_started_baking()


class SimulationScaleEquivalenceTest(AddonTestCase):
    simulation_scale = 2.0
    baked_frames = 20

    def baked_positions(self, *, geometric: bool) -> list[Vector]:
        api = addon().api
        sim_obj = addon().example.setup_example_simulation(
            bpy.context, "Simulation Scale", self.simulation_scale, geometric=geometric
        )
        sim_obj.squishy_volumes.compute_device = device()
        api.record_input(sim_obj)
        api.bake(sim_obj, bake_frames=self.baked_frames)
        self.assertEqual(
            api.wait_until_baked(sim_obj, timeout_sec=BAKE_TIMEOUT_SEC),
            self.baked_frames,
        )
        self.assertEqual(api.bake_errors(sim_obj), [])
        [cube] = [
            obj
            for obj in input_objects(sim_obj)
            if obj.squishy_volumes.input_type == "Particles"
        ]
        [output_obj] = api.output_objects(sim_obj, cube)
        output_obj.modifiers["Squishy Volumes Output"].show_viewport = False
        scene = bpy.context.scene
        scene.frame_set(scene.frame_start + self.baked_frames - 1)
        evaluated = output_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [output_obj.matrix_world @ point.co for point in evaluated.data.points]

    def test_scaling_the_geometry_matches_the_simulation_scale(self):
        by_parameter = self.baked_positions(geometric=False)
        by_geometry = self.baked_positions(geometric=True)

        self.assertEqual(len(by_geometry), len(by_parameter))
        self.assertGreater(len(by_parameter), 0)
        lowest = min(position.z for position in by_parameter)
        self.assertTrue(-2.0 < lowest < -1.5, lowest)
        for geometric, parametric in zip(by_geometry, by_parameter, strict=True):
            scaled = geometric * self.simulation_scale
            self.assertLess((scaled - parametric).length, 1e-4)


class ExampleInNewSceneTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.original_scene = bpy.context.scene
        bpy.ops.scene.squishy_volumes_add_example_simulation(
            startup_choice="Boing Block", new_scene=True
        )
        [self.sim_obj] = simulation_objects()

    def tearDown(self):
        addon().api.pause_bake(self.sim_obj)
        addon().api.wait_until_baked(self.sim_obj, timeout_sec=BAKE_TIMEOUT_SEC)
        super().tearDown()

    def test_switches_to_a_scene_holding_the_example(self):
        scene = bpy.context.scene
        self.assertNotEqual(scene, self.original_scene)
        self.assertIn(
            bpy.data.collections[self.sim_obj.name], list(scene.collection.children)
        )
        self.assertEqual(
            [marker.name for marker in scene.timeline_markers], [self.sim_obj.name] * 2
        )

    def test_leaves_the_original_scene_untouched(self):
        self.assertEqual(list(self.original_scene.collection.all_objects), [])
        self.assertEqual(list(self.original_scene.collection.children), [])
        self.assertEqual(len(self.original_scene.timeline_markers), 0)


class ExampleWithoutDiskSpaceTest(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.preferences = addon().get_preferences.get_preferences()
        self.checked_disk_space = self.preferences.sanity_check_allowed_disk_space
        self.preferences.sanity_check_allowed_disk_space = True

    def tearDown(self):
        self.preferences.sanity_check_allowed_disk_space = self.checked_disk_space
        super().tearDown()

    def test_setup_finishes_without_baking(self):
        bake_module = sys.modules[f"{addon().__name__}.api.bake"]
        with mock.patch.object(bake_module, "giga_f32_to_u64", return_value=10**18):
            result = bpy.ops.scene.squishy_volumes_add_example_simulation(
                startup_choice="Boing Block"
            )

        self.assertEqual(result, {"FINISHED"})
        [sim_obj] = simulation_objects()
        self.assertEqual(bpy.context.scene.squishy_volumes.selected_simulation, sim_obj)
        self.assertFalse(addon().api.is_baking(sim_obj))
        self.assertEqual(addon().api.baked_frames(sim_obj), 0)
        self.assertIsNotNone(simulation_handle(sim_obj).last_error)


class ExampleWithFailedRecordingTest(AddonTestCase):
    def test_setup_finishes_without_recording(self):
        api = addon().api
        failure = api.CaptureRangeError("no frames to record")
        with mock.patch.object(api, "record_input", side_effect=failure):
            result = bpy.ops.scene.squishy_volumes_add_example_simulation(
                startup_choice="Boing Block"
            )

        self.assertEqual(result, {"FINISHED"})
        [sim_obj] = simulation_objects()
        self.assertEqual(bpy.context.scene.squishy_volumes.selected_simulation, sim_obj)
        self.assertNotEqual(input_objects(sim_obj), [])
        self.assertIsNone(simulation_handle(sim_obj))


class ExampleInUnsavedFileTest(AddonTestCase):
    def test_refuses_before_changing_anything(self):
        bpy.ops.wm.read_homefile(use_empty=True)

        with self.assertRaises(RuntimeError):
            bpy.ops.scene.squishy_volumes_add_example_simulation(
                startup_choice="Boing Block"
            )

        self.assertEqual(list(bpy.data.objects), [])
        self.assertEqual(list(bpy.data.collections), [])
        self.assertEqual(list(bpy.data.meshes), [])
        self.assertEqual(list(bpy.data.cache_files), [])


class PaletteTest(AddonTestCase):
    def palette(self):
        return addon().example.palette

    def saturations(self, colors) -> list[float]:
        return [
            colorsys.rgb_to_hsv(*self.palette().linear_color(color)[:3])[1]
            for color in colors
        ]

    def test_colliders_are_calmer_than_particles(self):
        palette = self.palette()
        self.assertLess(
            max(self.saturations(palette.COLLIDER_COLORS)),
            min(self.saturations(palette.PARTICLE_COLORS)),
        )
