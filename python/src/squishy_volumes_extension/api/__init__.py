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

from ..errors import (
    BakeFailed,
    BakeTimeout,
    CaptureRangeError,
    ColliderTopologyChanged,
    InsufficientDiskSpace,
    InvalidBakeRange,
    InvalidInput,
    InvalidRenderSetup,
    ScaledInputError,
    SimulationNotFound,
    SimulationNotLoaded,
    SquishyVolumesError,
    UnresolvableCacheDirectory,
)
from .bake import (
    bake,
    bake_errors,
    baked_frames,
    clear_bake_errors,
    is_baking,
    pause_bake,
    wait_until_baked,
)
from .cache_files import output_cache_files
from .inputs import (
    COLLIDER,
    PARTICLES,
    add_input,
    add_output,
    add_skin,
    copy_alembic_attributes,
    input_problem,
    is_input,
    output_objects,
    remove_input,
)
from .record import (
    capture_range,
    iter_record_input,
    record_input,
    set_capture_range,
)
from .render import (
    PREVIEW,
    RENDER_PRESETS,
    SHOWCASE,
    set_up_render,
)
from .simulation import (
    add_simulation,
    clone_simulation,
    find_simulation,
    find_simulation_by_name,
    input_objects,
    reload,
    reload_all,
    remove_simulation,
    simulations,
)
from .tools import (
    add_drivers,
    add_goals,
    backface_culling,
    restrict_view,
    set_modifier_input,
    show_backface_culling,
)

__all__ = [
    "COLLIDER",
    "PARTICLES",
    "PREVIEW",
    "RENDER_PRESETS",
    "SHOWCASE",
    "BakeFailed",
    "BakeTimeout",
    "CaptureRangeError",
    "ColliderTopologyChanged",
    "InsufficientDiskSpace",
    "InvalidBakeRange",
    "InvalidInput",
    "InvalidRenderSetup",
    "ScaledInputError",
    "SimulationNotFound",
    "SimulationNotLoaded",
    "SquishyVolumesError",
    "UnresolvableCacheDirectory",
    "add_drivers",
    "add_goals",
    "add_input",
    "add_output",
    "add_simulation",
    "add_skin",
    "backface_culling",
    "bake",
    "bake_errors",
    "baked_frames",
    "capture_range",
    "clear_bake_errors",
    "clone_simulation",
    "copy_alembic_attributes",
    "find_simulation",
    "find_simulation_by_name",
    "input_objects",
    "input_problem",
    "is_baking",
    "is_input",
    "iter_record_input",
    "output_cache_files",
    "output_objects",
    "pause_bake",
    "record_input",
    "reload",
    "reload_all",
    "remove_input",
    "remove_simulation",
    "restrict_view",
    "set_capture_range",
    "set_modifier_input",
    "set_up_render",
    "show_backface_culling",
    "simulations",
    "wait_until_baked",
]
