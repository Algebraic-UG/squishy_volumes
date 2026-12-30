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

import sys
from pathlib import Path
from unittest import mock

import bpy

from .support import (
    AddonTestCase,
    add_mesh_object,
    addon,
    api,
    cache_directory,
    device,
    simulation_handle,
)


def add_primitive(add_operator, **kwargs) -> bpy.types.Object:
    add_operator(**kwargs)
    return bpy.context.active_object


REJECTED_TRIANGLE_AREA = 5e-6


def popup_module():
    return sys.modules[f"{addon().__name__}.operators.popup"]


def input_capture_module():
    return sys.modules[f"{addon().__name__}.input_capture"]


def stored_triangle_areas(obj: bpy.types.Object) -> list[float]:
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    positions = [entry.vector for entry in mesh.attributes["sv_position"].data]
    areas = []
    for polygon in mesh.polygons:
        a, b, c = (positions[index] for index in polygon.vertices)
        areas.append((b - a).cross(c - a).length / 2)
    return areas


class RecordTestCase(AddonTestCase):
    def setUp(self):
        super().setUp()
        self.sim_obj = api().add_simulation("Jelly")
        self.cube = add_primitive(bpy.ops.mesh.primitive_cube_add, size=2)
        api().add_input(self.sim_obj, self.cube, api().PARTICLES)
        self.plane = add_primitive(
            bpy.ops.mesh.primitive_plane_add, size=10, location=(0, 0, -2)
        )
        api().add_input(self.sim_obj, self.plane, api().COLLIDER)
        api().set_capture_range(self.sim_obj, 1, 3)
        bpy.context.scene.frame_set(7)


class RecordInputTest(RecordTestCase):
    def test_records_every_frame_of_the_capture_range(self):
        self.assertEqual(api().record_input(self.sim_obj), 3)

        header = simulation_handle(self.sim_obj).input_header()
        self.assertEqual(set(header["objects"]), {"Cube", "Plane"})
        self.assertGreater(header["total_particles"], 0)

    def test_yields_the_number_of_recorded_frames(self):
        self.assertEqual(list(api().iter_record_input(self.sim_obj)), [1, 2, 3])

    def test_restores_the_current_frame(self):
        api().record_input(self.sim_obj)

        self.assertEqual(bpy.context.scene.frame_current, 7)

    def test_displays_frames_relative_to_the_capture_start(self):
        api().set_capture_range(self.sim_obj, 4, 6)

        api().record_input(self.sim_obj)

        sim_props = self.sim_obj.squishy_volumes
        self.assertEqual(
            (sim_props.capture_start_frame, sim_props.capture_end_frame), (4, 6)
        )
        [cache_file] = api().output_cache_files(self.sim_obj)
        cache_path = Path(bpy.path.abspath(cache_file.filepath))
        self.assertEqual(cache_path.parent, cache_directory(self.sim_obj))
        bpy.context.scene.frame_set(5)
        self.assertEqual(cache_file.frame, 1)

    def test_records_attributes_enabled_after_the_last_evaluation(self):
        bpy.context.evaluated_depsgraph_get()
        [gradient] = [
            attribute
            for attribute in self.cube.squishy_volumes.alembic_attributes
            if attribute.name == "Position Gradient"
        ]
        gradient.enabled = True

        api().record_input(self.sim_obj)

        header = simulation_handle(self.sim_obj).input_header()
        self.assertIn(
            "PositionGradientX",
            header["objects"]["Cube"]["Particles"]["alembic_attributes"],
        )

    def test_recording_again_discards_baked_frames(self):
        sim_props = self.sim_obj.squishy_volumes
        sim_props.bake_frames = 2
        sim_props.compute_device = device()
        bpy.ops.scene.squishy_volumes_record_input_to_cache(
            session_uid=sim_props.id_data.session_uid, start_baking=True
        )
        api().wait_until_baked(self.sim_obj, timeout_sec=300)
        self.assertEqual(simulation_handle(self.sim_obj).available_frames(), 2)

        api().record_input(self.sim_obj)

        self.assertEqual(simulation_handle(self.sim_obj).available_frames(), 0)

    def test_closing_the_recording_early_leaves_no_simulation(self):
        recording = api().iter_record_input(self.sim_obj)
        next(recording)

        recording.close()

        self.assertIsNone(simulation_handle(self.sim_obj))
        self.assertEqual(bpy.context.scene.frame_current, 7)
        self.assertEqual(api().record_input(self.sim_obj), 3)

    def test_a_second_recording_fails_while_the_first_runs(self):
        first = api().iter_record_input(self.sim_obj)
        next(first)

        with self.assertRaises(RuntimeError):
            api().record_input(self.sim_obj)

        self.assertEqual(list(first), [2, 3])
        self.assertIsNotNone(simulation_handle(self.sim_obj))


class RecordErrorTest(RecordTestCase):
    def test_a_recording_failing_outside_its_frames_can_be_recorded_again(self):
        record_module = sys.modules[f"{addon().__name__}.api.record"]
        failure = RuntimeError("driver update failed")
        with (
            mock.patch.object(
                record_module, "update_frame_driver", side_effect=failure
            ),
            self.assertRaises(RuntimeError),
        ):
            api().record_input(self.sim_obj)

        self.assertEqual(api().record_input(self.sim_obj), 3)

    def test_broken_markers_keep_the_previous_recording(self):
        api().record_input(self.sim_obj)
        scene = bpy.context.scene
        scene.timeline_markers.remove(scene.timeline_markers[0])

        with self.assertRaises(api().CaptureRangeError):
            api().record_input(self.sim_obj)

        self.assertIsNotNone(simulation_handle(self.sim_obj))

    def test_capture_range_must_not_end_before_it_starts(self):
        with self.assertRaises(api().CaptureRangeError):
            api().set_capture_range(self.sim_obj, 5, 4)

    def test_scaled_particles_are_rejected_until_fixed(self):
        self.cube.scale = (2.0, 2.0, 2.0)

        with self.assertRaises(api().ScaledInputError):
            api().record_input(self.sim_obj)

        self.assertIsNone(simulation_handle(self.sim_obj))
        self.assertEqual(bpy.context.scene.frame_current, 7)
        self.cube.scale = (1.0, 1.0, 1.0)
        self.assertEqual(api().record_input(self.sim_obj), 3)

    def test_flag_attributes_must_be_integers_on_points(self):
        self.cube.modifiers.clear()
        attributes = self.cube.data.attributes
        attributes.new("sv_flags", "INT", "POINT")
        for data_type, domain in (("BOOLEAN", "POINT"), ("INT", "FACE")):
            with self.subTest(data_type=data_type, domain=domain):
                mask = attributes.new("sv_mask", data_type, domain)

                with self.assertRaisesRegex(api().InvalidInput, "sv_mask"):
                    api().record_input(self.sim_obj)

                attributes.remove(mask)

    def test_attributes_of_the_wrong_type_or_domain_are_named(self):
        self.cube.modifiers.clear()
        attributes = self.cube.data.attributes
        for data_type, domain in (
            ("BOOLEAN", "POINT"),
            ("FLOAT2", "POINT"),
            ("FLOAT", "FACE"),
        ):
            with self.subTest(data_type=data_type, domain=domain):
                density = attributes.new("sv_density", data_type, domain)

                with self.assertRaises(RuntimeError) as raised:
                    bpy.ops.scene.squishy_volumes_record_input_to_cache(
                        session_uid=self.sim_obj.session_uid
                    )
                attributes.remove(density)

                self.assertIn(
                    f"sv_density of Cube is a {data_type} attribute "
                    f"on the {domain} domain, but has to be FLOAT on POINT.",
                    str(raised.exception),
                )

    def test_more_than_sixteen_colliders_are_rejected(self):
        for index in range(16):
            collider = add_primitive(
                bpy.ops.mesh.primitive_plane_add, location=(index * 3, 0, -5)
            )
            api().add_input(self.sim_obj, collider, api().COLLIDER)

        with self.assertRaises(api().InvalidInput):
            api().record_input(self.sim_obj)


class DegenerateColliderTest(RecordTestCase):
    def test_removes_degenerate_triangles_unless_disabled(self):
        hourglass = add_mesh_object("Hourglass")
        pinch = (0.5, 0.5, -3)
        corners = [(0, 0, -3), (1, 0, -3), pinch, (1, 1, -3), (0, 1, -3), pinch]
        hourglass.data.from_pydata(corners, [], [range(6)])
        api().add_input(self.sim_obj, hourglass, api().COLLIDER)

        self.assertEqual(api().record_input(self.sim_obj), 3)
        self.assertGreaterEqual(
            min(stored_triangle_areas(hourglass)), REJECTED_TRIANGLE_AREA
        )

        [generator] = hourglass.modifiers
        api().set_modifier_input(generator, "Remove Degenerate Triangles", False)
        self.assertLess(min(stored_triangle_areas(hourglass)), REJECTED_TRIANGLE_AREA)

    def test_degenerate_area_follows_the_simulation_scale(self):
        simulation_scale = 10
        self.sim_obj.squishy_volumes.simulation_scale = simulation_scale
        sliver = add_mesh_object("Sliver")
        corners = [(0, 0, -3), (10, 0, -3), (0, 10, -3), (20, 0, -3), (30, 0, -3)]
        corners.append((25, 2e-5, -3))
        sliver.data.from_pydata(corners, [], [(0, 1, 2), (3, 4, 5)])
        api().add_input(self.sim_obj, sliver, api().COLLIDER)

        self.assertEqual(api().record_input(self.sim_obj), 3)
        self.assertGreaterEqual(
            min(stored_triangle_areas(sliver)) / simulation_scale**2,
            REJECTED_TRIANGLE_AREA,
        )

    def test_a_triangle_collapsing_during_the_capture_changes_the_topology(self):
        collapsing = add_mesh_object("Collapsing")
        corners = [(0, 0, -3), (1, 0, -3), (1, 1, -3), (0, 1, -3)]
        collapsing.data.from_pydata(corners, [], [(0, 1, 2), (0, 2, 3)])
        collapsing.shape_key_add(name="Basis")
        collapse = collapsing.shape_key_add(name="Collapse")
        collapse.data[3].co = corners[0]
        for frame, value in [(1, 0.0), (3, 1.0)]:
            collapse.value = value
            collapse.keyframe_insert("value", frame=frame)
        api().add_input(self.sim_obj, collapsing, api().COLLIDER)

        with self.assertRaises(api().ColliderTopologyChanged) as raised:
            api().record_input(self.sim_obj)

        self.assertEqual(
            popup_module().degenerate_triangle_collider(raised.exception), "Collapsing"
        )
        [toggle] = input_capture_module().remove_degenerate_triangles_toggles(
            collapsing
        )
        toggle.value = False
        collapsing.update_tag()
        self.assertEqual(api().record_input(self.sim_obj), 3)

    def test_other_topology_changes_offer_no_toggle(self):
        growing = add_mesh_object("Growing")
        growing.data.from_pydata([(0, 0, -3), (1, 0, -3), (1, 1, -3)], [], [range(3)])
        array = growing.modifiers.new("Array", type="ARRAY")
        for frame, count in [(1, 1), (3, 2)]:
            array.count = count
            array.keyframe_insert("count", frame=frame)
        api().add_input(self.sim_obj, growing, api().COLLIDER)
        [toggle] = input_capture_module().remove_degenerate_triangles_toggles(growing)
        toggle.value = False

        with self.assertRaises(api().ColliderTopologyChanged) as raised:
            api().record_input(self.sim_obj)

        self.assertEqual(
            popup_module().degenerate_triangle_collider(raised.exception), ""
        )
        self.assertEqual(
            raised.exception.__notes__, ["View the full message in 'Info'."]
        )


class UnsavedFileRecordTest(AddonTestCase):
    def test_blend_relative_cache_needs_a_saved_file(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        sim_obj = api().add_simulation("Jelly")
        cube = add_primitive(bpy.ops.mesh.primitive_cube_add, size=2)
        api().add_input(sim_obj, cube)

        with self.assertRaises(api().UnresolvableCacheDirectory):
            api().record_input(sim_obj)


class RecordOperatorTest(RecordTestCase):
    def test_records_without_a_window(self):
        bpy.ops.scene.squishy_volumes_record_input_to_cache(
            session_uid=self.sim_obj.session_uid
        )

        self.assertIsNotNone(simulation_handle(self.sim_obj))
        self.assertEqual(bpy.context.scene.frame_current, 7)

    def test_errors_raise_in_scripts(self):
        self.cube.scale = (2.0, 2.0, 2.0)

        with self.assertRaisesRegex(RuntimeError, self.cube.name):
            bpy.ops.scene.squishy_volumes_record_input_to_cache(
                session_uid=self.sim_obj.session_uid
            )
