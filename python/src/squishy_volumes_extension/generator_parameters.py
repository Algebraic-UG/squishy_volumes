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

from typing import NamedTuple


class GeneratorParameter(NamedTuple):
    identifier: str
    name: str
    description: str
    default: float
    min: float
    max: float | None = None


DENSITY = GeneratorParameter(
    identifier="density",
    name="Density",
    description="Density of the material in g/cm^3",
    default=1.0,
    min=1e-6,
)
YOUNGS_MODULUS = GeneratorParameter(
    identifier="youngs_modulus",
    name="Young's Modulus",
    description="Stiffness of the material in Megapascal",
    default=0.01,
    min=0.0,
)
POISSONS_RATIO = GeneratorParameter(
    identifier="poissons_ratio",
    name="Poisson's Ratio",
    description="How volume conserving the material should be",
    default=0.3,
    min=0.0,
    max=0.49,
)
FRICTION = GeneratorParameter(
    identifier="friction",
    name="Friction",
    description="Coulomb friction factor, also damps the normal bounce.",
    default=0.3,
    min=0.0,
    max=1.0,
)
