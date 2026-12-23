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

#[cfg(test)]
mod test;

use nalgebra::Matrix3;

use crate::{ParticleFlags, ParticleParameters, T, fluid_plasticity, sand_plasticity};

/// Breaks particles whose tensile energy reaches `mu / 2 * failure_strain^2`
/// and projects the deformation of broken ones like sand or liquid.
/// Permanent liquid turns the particle into a fluid with its own bulk modulus and exponent.
pub fn damage_plasticity(
    flags: &mut ParticleFlags,
    parameters: &ParticleParameters,
    position_gradient: &Matrix3<T>,
) -> Matrix3<T> {
    let stays_broken =
        flags.contains(ParticleFlags::DAMAGE_IS_PERMANENT | ParticleFlags::IS_BROKEN);
    let breaks = tensile_strain_squared(parameters.poissons_ratio, position_gradient)
        >= parameters.failure_strain * parameters.failure_strain;
    if !stays_broken && !breaks {
        return *position_gradient;
    }

    flags.insert(ParticleFlags::IS_BROKEN);
    if flags.contains(ParticleFlags::DAMAGE_TO_LIQUID) {
        if flags.contains(ParticleFlags::DAMAGE_IS_PERMANENT) {
            flags.remove(ParticleFlags::IS_SOLID);
            flags.insert(ParticleFlags::IS_FLUID);
        }
        fluid_plasticity(position_gradient)
    } else {
        sand_plasticity(
            parameters.mu(),
            parameters.lambda(),
            parameters.sand_alpha,
            position_gradient,
        )
    }
}

/// Twice the tensile part of the neo-Hookean energy divided by `mu`, which only depends on
/// Poisson's ratio. It equals the squared shear in simple shear.
///
/// The volumetric part counts only in expansion, similar to
/// [Wolper et al. 2019, "CD-MPM: Continuum Damage Material Point Methods for Dynamic Fracture Animation"](https://doi.org/10.1145/3306346.3322949).
pub fn tensile_strain_squared(poissons_ratio: T, position_gradient: &Matrix3<T>) -> T {
    let volume_ratio = position_gradient.determinant();
    let squared_stretches = position_gradient.norm_squared();
    if volume_ratio < 1. {
        return volume_ratio.powf(-2. / 3.) * squared_stretches - 3.;
    }
    let lambda_over_mu = 2. * poissons_ratio / (1. - 2. * poissons_ratio);
    let volumetric_strain = volume_ratio.ln();
    squared_stretches - 3. - 2. * volumetric_strain
        + lambda_over_mu * volumetric_strain * volumetric_strain
}
