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


class SquishyVolumesError(RuntimeError):
    error_code: str | None = None


class SimulationNotFound(SquishyVolumesError):
    pass


class InvalidInput(SquishyVolumesError):
    pass


class ScaledInputError(InvalidInput):
    pass


class ColliderTopologyChanged(InvalidInput):
    removing_degenerate_triangles: str | None = None


class CaptureRangeError(SquishyVolumesError):
    pass


class UnresolvableCacheDirectory(SquishyVolumesError):
    pass


class SimulationNotLoaded(SquishyVolumesError):
    pass


class InsufficientDiskSpace(SquishyVolumesError):
    pass


class InvalidBakeRange(SquishyVolumesError):
    pass


class BakeFailed(SquishyVolumesError):
    pass


class BakeTimeout(SquishyVolumesError):
    pass


class InvalidRenderSetup(SquishyVolumesError):
    pass


ERROR_CODES: dict[str, type[SquishyVolumesError]] = {
    "insufficient_disk_space": InsufficientDiskSpace,
    "collider_topology_changed": ColliderTopologyChanged,
}


def classify_error(error: RuntimeError) -> RuntimeError:
    code = getattr(error, "error_code", None)
    if code is None:
        return error
    classified = ERROR_CODES.get(code, SquishyVolumesError)(str(error))
    classified.error_code = code
    return classified
