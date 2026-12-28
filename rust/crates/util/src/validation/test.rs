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

use super::*;

const SOLID: ParticleFlags = ParticleFlags::IS_SOLID.union(ParticleFlags::IS_ACTIVE);
const FLUID: ParticleFlags = ParticleFlags::IS_FLUID.union(ParticleFlags::IS_ACTIVE);

fn validate(
    flags: ParticleFlags,
    change: impl FnOnce(&mut ParticleParameters),
) -> Result<(), InvalidParticle> {
    let mut parameters = ParticleParameters::default();
    change(&mut parameters);
    validate_particle(flags, &parameters, 1000.)
}

#[test]
fn materials_without_stiffness_are_valid() {
    assert!(validate(SOLID, |p| p.youngs_modulus = 0.).is_ok());
    assert!(validate(FLUID, |p| p.bulk_modulus = 0.).is_ok());
}

#[test]
fn poissons_ratio_must_be_at_least_zero_and_below_one_half() {
    assert!(validate(SOLID, |p| p.poissons_ratio = 0.).is_ok());
    for poissons_ratio in [-0.1, 0.5, T::NAN] {
        assert!(
            matches!(
                validate(SOLID, |p| p.poissons_ratio = poissons_ratio),
                Err(InvalidParticle::Energy(
                    EnergyError::PoissonsRatioOutOfBounds(_)
                ))
            ),
            "{poissons_ratio}"
        );
    }
}

#[test]
fn not_finite_parameters_are_invalid() {
    for value in [T::NAN, T::INFINITY] {
        assert!(matches!(
            validate(SOLID, |p| p.density = value),
            Err(InvalidParticle::DensityOutOfBounds(_))
        ));
        assert!(matches!(
            validate(SOLID, |p| p.initial_size = value),
            Err(InvalidParticle::SizeOutOfBounds(_))
        ));
        assert!(matches!(
            validate(SOLID, |p| p.youngs_modulus = value),
            Err(InvalidParticle::Energy(
                EnergyError::YoungsModulusOutOfBounds(_)
            ))
        ));
        assert!(matches!(
            validate(FLUID, |p| p.bulk_modulus = value),
            Err(InvalidParticle::Energy(
                EnergyError::BulkModulusOutOfBounds(_)
            ))
        ));
        assert!(matches!(
            validate(SOLID | ParticleFlags::USE_SAND_ALPHA, |p| p.sand_alpha =
                value),
            Err(InvalidParticle::SandAlphaOutOfBounds(_))
        ));
        assert!(matches!(
            validate(FLUID | ParticleFlags::USE_VISCOSITY, |p| p.viscosity_bulk =
                value),
            Err(InvalidParticle::ViscosityBulkOutOfBounds(_))
        ));
    }
}

#[test]
fn goal_stiffness_must_be_finite_but_may_be_negative() {
    let goal_stiffness = |value| {
        validate_particle(
            SOLID | ParticleFlags::HAS_GOAL,
            &ParticleParameters::default(),
            value,
        )
    };
    assert!(goal_stiffness(-1.).is_ok());
    for value in [f32::NAN, f32::INFINITY] {
        assert!(matches!(
            goal_stiffness(value),
            Err(InvalidParticle::GoalStiffnessNotFinite(_))
        ));
    }
}

#[test]
fn negative_parameters_are_invalid() {
    assert!(validate(SOLID, |p| p.density = 0.).is_err());
    assert!(validate(SOLID, |p| p.youngs_modulus = -1.).is_err());
    assert!(validate(FLUID, |p| p.bulk_modulus = -1.).is_err());
    assert!(validate(FLUID, |p| p.exponent = 1).is_err());
    assert!(
        validate(SOLID | ParticleFlags::USE_VISCOSITY, |p| p
            .viscosity_dynamic =
            -1.)
        .is_err()
    );
}

#[test]
fn parameters_of_the_other_material_are_ignored() {
    assert!(validate(SOLID, |p| p.bulk_modulus = T::NAN).is_ok());
    assert!(validate(FLUID, |p| p.youngs_modulus = T::NAN).is_ok());
    assert!(validate(SOLID, |p| p.viscosity_dynamic = -1.).is_ok());
}

#[test]
fn a_particle_must_be_either_solid_or_fluid() {
    for flags in [ParticleFlags::IS_ACTIVE, SOLID | FLUID] {
        assert!(matches!(
            validate(flags, |_| {}),
            Err(InvalidParticle::SolidXorFluid)
        ));
    }
}

#[test]
fn unknown_flags_are_invalid() {
    assert!(matches!(
        validate(SOLID | ParticleFlags(1 << 31), |_| {}),
        Err(InvalidParticle::UnknownFlags(0x8000_0000))
    ));
}

#[test]
fn inactive_particles_are_not_checked() {
    assert!(validate(ParticleFlags::IS_SOLID, |p| p.density = T::NAN).is_ok());
}
