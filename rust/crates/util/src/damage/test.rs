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

use crate::{
    elastic_energy_neo_hookean,
    test_data::{
        assert_relative_close, assert_relative_norm_close, test_general_deformations,
        test_pure_compressions, test_pure_expansions, test_shear_stiff_parameters,
    },
};

use super::*;

const TOLERANCE: T = 1e-3;
const DAMAGE: ParticleFlags = ParticleFlags::IS_SOLID.union(ParticleFlags::USE_DAMAGE);

fn simple_shear(shear: T) -> Matrix3<T> {
    Matrix3::new(1., shear, 0., 0., 1., 0., 0., 0., 1.)
}

fn parameters() -> ParticleParameters {
    ParticleParameters {
        failure_strain: 0.5,
        sand_alpha: 0.,
        ..Default::default()
    }
}

#[test]
fn tensile_strain_is_the_energy_without_compression() {
    for parameters in test_shear_stiff_parameters() {
        for deformation in [test_general_deformations(), test_pure_expansions()].concat() {
            let position_gradient = deformation.position_gradient();
            let volume_ratio = position_gradient.determinant();
            let without_compression = position_gradient / volume_ratio.min(1.).cbrt();
            let energy = elastic_energy_neo_hookean(
                parameters.mu(),
                parameters.lambda(),
                &without_compression,
            );
            assert_relative_close(
                2. * energy / parameters.mu(),
                tensile_strain_squared(parameters.poissons_ratio, &position_gradient),
                TOLERANCE,
            );
        }
    }
}

#[test]
fn breaks_at_the_failure_strain_in_simple_shear() {
    for (shear, is_broken) in [(0.49, false), (0.51, true)] {
        let mut flags = DAMAGE;
        plasticity(&mut flags, &parameters(), &simple_shear(shear));
        assert_eq!(flags.contains(ParticleFlags::IS_BROKEN), is_broken);
    }
}

#[test]
fn uniform_compression_never_breaks() {
    let parameters = ParticleParameters {
        failure_strain: 0.01,
        ..parameters()
    };
    for deformation in test_pure_compressions() {
        let mut flags = DAMAGE;
        plasticity(&mut flags, &parameters, &deformation.position_gradient());
        assert!(!flags.contains(ParticleFlags::IS_BROKEN), "{deformation:?}");
    }
}

#[test]
fn only_permanent_damage_keeps_projecting_small_deformations() {
    let small = simple_shear(0.1);
    let released = |flags| plasticity(&mut { flags }, &parameters(), &small);
    let broken = DAMAGE | ParticleFlags::IS_BROKEN;

    assert_eq!(released(broken), small);
    let released = released(broken | ParticleFlags::DAMAGE_IS_PERMANENT);
    assert_relative_norm_close(
        &Matrix3::identity(),
        &(released.transpose() * released),
        TOLERANCE,
    );
}

#[test]
fn only_permanent_liquid_becomes_a_fluid() {
    let turns_fluid = |flags| {
        let mut flags = DAMAGE | flags;
        plasticity(&mut flags, &parameters(), &simple_shear(1.));
        flags.contains(ParticleFlags::IS_FLUID) && !flags.contains(ParticleFlags::IS_SOLID)
    };
    let permanent = ParticleFlags::DAMAGE_IS_PERMANENT;
    let liquid = ParticleFlags::DAMAGE_TO_LIQUID;

    assert!(turns_fluid(permanent | liquid));
    assert!(!turns_fluid(liquid));
    assert!(!turns_fluid(permanent));
}

#[test]
fn sand_releases_expansion_and_liquid_keeps_the_volume() {
    let expanded = Matrix3::from_diagonal_element(1.5);
    let project = |flags| plasticity(&mut { flags }, &parameters(), &expanded).determinant();

    assert_relative_close(1., project(DAMAGE), TOLERANCE);
    assert_relative_close(
        expanded.determinant(),
        project(DAMAGE | ParticleFlags::DAMAGE_TO_LIQUID),
        TOLERANCE,
    );
    assert_relative_close(
        expanded.determinant(),
        project(DAMAGE | ParticleFlags::DAMAGE_TO_LIQUID | ParticleFlags::USE_SAND_ALPHA),
        TOLERANCE,
    );
}
