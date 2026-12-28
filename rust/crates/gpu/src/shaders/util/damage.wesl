// SPDX-License-Identifier: AGPL-3.0-or-later
//
// This file is part of the Squishy Volumes extension.
// Copyright (C) 2025-2026  Algebraic UG (haftungsbeschränkt)
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

fn tensile_strain_squared(poissons_ratio: f32, position_gradient: mat3x3f) -> f32 {
    let volume_ratio = determinant(position_gradient);
    let squared_stretches = dot(position_gradient[0], position_gradient[0])
        + dot(position_gradient[1], position_gradient[1])
        + dot(position_gradient[2], position_gradient[2]);
    if volume_ratio < 1. {
        return pow(volume_ratio, -2. / 3.) * squared_stretches - 3.;
    }
    let lambda_over_mu = 2. * poissons_ratio / (1. - 2. * poissons_ratio);
    let volumetric_strain = log(volume_ratio);
    return squared_stretches - 3. - 2. * volumetric_strain
        + lambda_over_mu * volumetric_strain * volumetric_strain;
}
