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

use thiserror::Error;

use crate::{
    EnergyError, ParticleFlags, ParticleParameters, T, bulk_modulus_in_bounds, ensure_err,
    exponent_in_bounds, is_finite_and_at_least_zero, poissons_ratio_in_bounds,
    youngs_modulus_in_bounds,
};

#[derive(Error, Debug, Clone, Copy)]
pub enum InvalidParticle {
    #[error("some flags are set that are not known: {0:b}")]
    UnknownFlags(u32),

    #[error("the particle solid or fluid flag must be set, but not both")]
    SolidXorFluid,

    #[error("density must be finite and greater than 0, but is {0}")]
    DensityOutOfBounds(T),

    #[error("size must be finite and greater than 0, but is {0}")]
    SizeOutOfBounds(T),

    #[error("dynamic viscosity must be finite and at least 0, but is {0}")]
    ViscosityDynamicOutOfBounds(T),

    #[error("bulk viscosity must be finite and at least 0, but is {0}")]
    ViscosityBulkOutOfBounds(T),

    #[error("sand alpha must be finite and at least 0, but is {0}")]
    SandAlphaOutOfBounds(T),

    #[error("failure strain must be finite and at least 0, but is {0}")]
    FailureStrainOutOfBounds(T),

    #[error("goal stiffness must be finite, but is {0}")]
    GoalStiffnessNotFinite(f32),

    #[error("invalid material parameters")]
    Energy(#[from] EnergyError),
}

/// Checks the inputs an active particle is simulated with; inactive particles always pass.
pub fn validate_particle(
    flags: ParticleFlags,
    parameters: &ParticleParameters,
    goal_stiffness: f32,
) -> Result<(), InvalidParticle> {
    if !flags.contains(ParticleFlags::IS_ACTIVE) {
        return Ok(());
    }

    let unknown_flags = flags.bits() & !ParticleFlags::all().bits();
    if unknown_flags != 0 {
        return Err(InvalidParticle::UnknownFlags(unknown_flags));
    }

    let is_solid = flags.contains(ParticleFlags::IS_SOLID);
    if is_solid == flags.contains(ParticleFlags::IS_FLUID) {
        return Err(InvalidParticle::SolidXorFluid);
    }

    ensure_err!(
        is_finite_and_greater_than_zero(parameters.density),
        InvalidParticle::DensityOutOfBounds(parameters.density),
    );
    ensure_err!(
        is_finite_and_greater_than_zero(parameters.initial_size),
        InvalidParticle::SizeOutOfBounds(parameters.initial_size),
    );

    if is_solid {
        youngs_modulus_in_bounds(parameters.youngs_modulus)?;
        poissons_ratio_in_bounds(parameters.poissons_ratio)?;
        if flags.intersects(ParticleFlags::USE_SAND_ALPHA | ParticleFlags::USE_DAMAGE) {
            ensure_err!(
                is_finite_and_at_least_zero(parameters.sand_alpha),
                InvalidParticle::SandAlphaOutOfBounds(parameters.sand_alpha),
            );
        }
        if flags.contains(ParticleFlags::USE_DAMAGE) {
            ensure_err!(
                is_finite_and_at_least_zero(parameters.failure_strain),
                InvalidParticle::FailureStrainOutOfBounds(parameters.failure_strain),
            );
        }
    }

    let becomes_fluid = flags.contains(
        ParticleFlags::USE_DAMAGE
            | ParticleFlags::DAMAGE_IS_PERMANENT
            | ParticleFlags::DAMAGE_TO_LIQUID,
    );
    if !is_solid || becomes_fluid {
        bulk_modulus_in_bounds(parameters.bulk_modulus)?;
        exponent_in_bounds(parameters.exponent)?;
    }

    if flags.contains(ParticleFlags::USE_VISCOSITY) {
        ensure_err!(
            is_finite_and_at_least_zero(parameters.viscosity_dynamic),
            InvalidParticle::ViscosityDynamicOutOfBounds(parameters.viscosity_dynamic),
        );
        ensure_err!(
            is_finite_and_at_least_zero(parameters.viscosity_bulk),
            InvalidParticle::ViscosityBulkOutOfBounds(parameters.viscosity_bulk),
        );
    }

    if flags.contains(ParticleFlags::HAS_GOAL) {
        ensure_err!(
            goal_stiffness.is_finite(),
            InvalidParticle::GoalStiffnessNotFinite(goal_stiffness),
        );
    }

    Ok(())
}

fn is_finite_and_greater_than_zero(value: T) -> bool {
    value.is_finite() && value > 0.
}
