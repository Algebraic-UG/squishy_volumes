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
import platform
from copy import deepcopy
from typing import Any

import bpy
import numpy
from bpy.app.handlers import persistent

from .cache_paths import absolute_cache_directory
from .errors import classify_error
from .get_preferences import debug_log
from .hint_at_info import *
from .registration import add_handler, remove_handler
from .shim import *
from .version import is_compatible_version


@hint_at_info
def build_info() -> dict[str, Any]:
    return json.loads(squishy_volumes_wrap.build_info_as_json())


ADDON_VERSION = build_info()["wrapper"]["crate_info"]["version"]


def short_commit_id(crate_build_info: dict[str, Any]) -> str:
    git = (crate_build_info.get("version_control") or {}).get("Git")
    if git is None:
        return "unknown commit"
    dirty_marker = "-dirty" if git["dirty"] else ""
    return f"{git['commit_short_id']}{dirty_marker}"


def versioned_panel_label(label: str) -> str:
    return f"{label}  -  v{build_info()['wrapper']['crate_info']['version']}"


def build_summary() -> str:
    info = build_info()
    wrapper_commit = short_commit_id(info["wrapper"])
    core_libs_commit = short_commit_id(info["core_libs"])
    wrapper_built = info["wrapper"]["timestamp"][:19].replace("T", " ")
    summary = (
        f"v{info['wrapper']['crate_info']['version']}"
        f" ({wrapper_commit}, built {wrapper_built} UTC"
    )
    if core_libs_commit != wrapper_commit:
        summary += f", core libs {core_libs_commit}"
    return summary + ")"


@hint_at_info
def available_gpus() -> list[str]:
    return squishy_volumes_wrap.available_gpus()


DETECTED_DEVICES = [("CPU", f"CPU ({platform.processor()})", "")] + [
    (gpu, gpu, "") for gpu in available_gpus()
]


class SimulationInputHandle:
    def __init__(self, *, handle: squishy_volumes_wrap.SimulationInput):
        self.handle = handle

    @hint_at_info
    @staticmethod
    def new(
        *,
        session_uid: int,
        directory: str,
        input_header: dict[str, Any],
        max_bytes_on_disk: int,
    ) -> "SimulationInputHandle":
        return SimulationInputHandle(
            handle=squishy_volumes_wrap.SimulationInput.new(
                uuid=str(session_uid),
                directory=str(absolute_cache_directory(directory)),
                input_header=json.dumps(input_header),
                max_bytes_on_disk=max_bytes_on_disk,
            )
        )

    @hint_at_info
    def start_frame(self, *, frame_start: dict[str, Any]):
        self.handle.start_frame(frame_start=json.dumps(frame_start))

    @hint_at_info
    def record_input_float(self, *, meta: dict[str, Any], bulk: numpy.ndarray):
        self.handle.record_input_float(meta=json.dumps(meta), bulk=bulk)

    @hint_at_info
    def record_input_int(self, *, meta: dict[str, Any], bulk: numpy.ndarray):
        self.handle.record_input_int(meta=json.dumps(meta), bulk=bulk)

    @hint_at_info
    def drop(self):
        self.handle.drop()


_simulations: dict[int, "SimulationHandle"] = {}


class SimulationHandle:
    def __init__(self, *, handle: squishy_volumes_wrap.Simulation, directory: str):
        _simulations[int(handle.uuid())] = self
        self.handle = handle
        self.absolute_directory = absolute_cache_directory(directory)
        self.last_error = None
        self.poll_info = None
        self.bake_errors: list[RuntimeError] = []

    @staticmethod
    def exists(*, session_uid: int) -> bool:
        return session_uid in _simulations

    @staticmethod
    def get(*, session_uid: int) -> "SimulationHandle | None":
        return _simulations.get(session_uid)

    @hint_at_info
    @staticmethod
    def new(*, directory: str) -> "SimulationHandle":
        return SimulationHandle(
            handle=squishy_volumes_wrap.Simulation.new(), directory=directory
        )

    @hint_at_info
    @staticmethod
    def load(*, session_uid: int, directory: str) -> "SimulationHandle":
        return SimulationHandle(
            handle=squishy_volumes_wrap.Simulation.load(
                uuid=str(session_uid),
                directory=str(absolute_cache_directory(directory)),
            ),
            directory=directory,
        )

    @hint_at_info
    def input_header(self) -> dict[str, Any]:
        return json.loads(self.handle.input_header())

    def capture_start_frame(self) -> int:
        return self.input_header()["consts"]["capture_start_frame"]

    def poll(self) -> bool:
        poll_info = deepcopy(self.poll_info)
        try:
            self.poll_info = json.loads(self.handle.poll())
        except RuntimeError as error:
            return self._record_bake_error(classify_error(error))
        return poll_info != self.poll_info

    def _record_bake_error(self, error: RuntimeError) -> bool:
        if str(error) in map(str, self.bake_errors):
            return False
        self.bake_errors.append(error)
        return True

    @hint_at_info
    def baking(self) -> bool:
        return self.handle.baking()

    @hint_at_info
    def start_compute(
        self,
        *,
        compute_settings: dict[str, Any],
    ):
        self.clear_errors()
        self.handle.start_compute(
            compute_settings=json.dumps(compute_settings),
        )

    def clear_errors(self):
        self.bake_errors = []

    def pause_compute(self):
        try:
            self.handle.pause_compute()
        except RuntimeError as error:
            self._record_bake_error(classify_error(error))

    @hint_at_info
    def available_frames(self) -> int:
        return self.handle.available_frames()

    @hint_at_info
    def drop(self):
        _simulations.pop(int(self.handle.uuid()))
        self.handle.drop()

    @hint_at_info
    @staticmethod
    def drop_all():
        for simulation in _simulations.values():
            simulation.handle.drop()
        _simulations.clear()


def is_usable_simulation(obj: bpy.types.Object) -> bool:
    return is_simulation_in_scene(obj) and has_compatible_version(obj)


def is_simulation_in_scene(obj: bpy.types.Object) -> bool:
    return obj.squishy_volumes.is_simulation and is_local(obj) and bool(obj.users_scene)


def has_compatible_version(obj: bpy.types.Object) -> bool:
    return is_compatible_version(obj.squishy_volumes.version, ADDON_VERSION)


def is_local(obj: bpy.types.Object) -> bool:
    return obj.library is None and obj.override_library is None


# simulation objects can be deleted through uncontrolled means, for example, undo
@persistent
def prune_simulation_handles(scene):
    live_session_uids = [
        obj.session_uid for obj in bpy.data.objects if is_usable_simulation(obj)
    ]
    to_drop = [
        session_uid
        for session_uid in _simulations
        if session_uid not in live_session_uids
    ]
    for session_uid in to_drop:
        _simulations[session_uid].drop()


def register_prune_simulation_handles():
    add_handler(bpy.app.handlers.depsgraph_update_post, prune_simulation_handles)
    debug_log("prune simulation handles registered.")


def unregister_prune_simulation_handles():
    remove_handler(bpy.app.handlers.depsgraph_update_post, prune_simulation_handles)
    debug_log("prune simulation handles unregistered.")


@persistent
def drop_simulation_handles(*_):
    SimulationHandle.drop_all()


def register_drop_simulation_handles_on_load():
    add_handler(bpy.app.handlers.load_pre, drop_simulation_handles)


def unregister_drop_simulation_handles_on_load():
    remove_handler(bpy.app.handlers.load_pre, drop_simulation_handles)
