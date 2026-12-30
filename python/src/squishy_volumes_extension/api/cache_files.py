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

from ..bridge import SimulationHandle
from ..cache_paths import first_frame_file
from ..properties import OUTPUT_SEQUENCE, OUTPUT_STILL, get_output_cache_files


def output_cache_files(sim_obj: bpy.types.Object) -> list[bpy.types.CacheFile]:
    return get_output_cache_files(sim_obj)


def output_cache_file(
    sim_obj: bpy.types.Object, *, still: bool = False, offset: int = 0
) -> bpy.types.CacheFile:
    kind = OUTPUT_STILL if still else OUTPUT_SEQUENCE
    for cache_file in get_output_cache_files(sim_obj):
        props = cache_file.squishy_volumes
        if props.kind == kind and props.offset == offset:
            return cache_file
    cache_file = new_cache_file(
        sim_obj.squishy_volumes.directory,
        capture_start(sim_obj),
        kind=kind,
        offset=offset,
    )
    register_cache_file(sim_obj, cache_file)
    return cache_file


def register_cache_file(sim_obj: bpy.types.Object, cache_file: bpy.types.CacheFile):
    sim_obj.squishy_volumes.output_cache_files.add().cache_file = cache_file


def new_cache_file(
    directory: str,
    capture_start_frame: int,
    *,
    kind: str = OUTPUT_SEQUENCE,
    offset: int = 0,
) -> bpy.types.CacheFile:
    filepath = first_frame_file(directory)
    existing = set(bpy.data.cache_files)
    # bpy.data.cache_files has no new(), only this operator creates one
    bpy.ops.cachefile.open(filepath=bpy.path.abspath(filepath))
    created = set(bpy.data.cache_files) - existing
    if len(created) != 1:
        raise RuntimeError("File cache creation failed")
    cache_file = created.pop()
    cache_file.filepath = filepath
    cache_file.is_sequence = True
    cache_file.override_frame = True
    props = cache_file.squishy_volumes
    props.kind = kind
    props.offset = offset
    if kind == OUTPUT_SEQUENCE:
        cache_file.driver_add("frame")
    _show_frames(cache_file, capture_start_frame)
    return cache_file


def update_frame_driver(sim_props, capture_start_frame: int):
    for cache_file in get_output_cache_files(sim_props.id_data):
        _show_frames(cache_file, capture_start_frame)


def _show_frames(cache_file: bpy.types.CacheFile, capture_start_frame: int):
    props = cache_file.squishy_volumes
    if props.kind == OUTPUT_STILL:
        cache_file.frame = props.offset
        return
    if cache_file.animation_data is None:
        return
    frame_driver = cache_file.animation_data.drivers.find("frame")
    if frame_driver is None:
        return
    shift = capture_start_frame - props.offset
    sign = "-" if shift >= 0 else "+"
    frame_driver.driver.expression = f"frame {sign} {abs(shift)}"


def release_cache_files(sim_props):
    # Windows can't remove frames Blender keeps open, see
    # https://github.com/Algebraic-UG/squishy_volumes/issues/421
    # A changed filepath closes the frame on the next evaluation and the restored
    # one only reopens on the evaluation after that. Reloading a cache file through
    # its layers closes it right away, but reopens the frames of the other ones.
    cache_files = get_output_cache_files(sim_props.id_data)
    filepaths = [cache_file.filepath for cache_file in cache_files]
    for cache_file in cache_files:
        cache_file.filepath = "//squishy_volumes_release_handle.abc"
    bpy.context.evaluated_depsgraph_get()
    for cache_file, filepath in zip(cache_files, filepaths, strict=True):
        cache_file.filepath = filepath


def capture_start(sim_obj: bpy.types.Object) -> int:
    sim_props = sim_obj.squishy_volumes
    sim_handle = SimulationHandle.get(session_uid=sim_obj.session_uid)
    if sim_handle is None:
        return sim_props.capture_start_frame
    return sim_handle.capture_start_frame()
