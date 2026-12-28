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
        assert_eq!(
            breaks(DAMAGE, &parameters(), &simple_shear(shear)),
            is_broken
        );
    }
}

#[test]
fn uniform_compression_never_breaks() {
    let parameters = ParticleParameters {
        failure_strain: 0.01,
        ..parameters()
    };
    for deformation in test_pure_compressions() {
        assert!(
            !breaks(DAMAGE, &parameters, &deformation.position_gradient()),
            "{deformation:?}"
        );
    }
}

#[test]
fn only_permanent_damage_changes_the_material() {
    let permanent = DAMAGE | ParticleFlags::DAMAGE_IS_PERMANENT;
    let small = simple_shear(0.1);

    for (initial, expected) in [
        (DAMAGE, DAMAGE),
        (permanent, permanent | ParticleFlags::USE_SAND_ALPHA),
    ] {
        let mut flags = initial;
        assert_eq!(plasticity(&mut flags, &mut parameters(), &small), small);
        assert_eq!(flags, initial);

        let released = plasticity(&mut flags, &mut parameters(), &simple_shear(1.));
        assert_eq!(flags, expected | ParticleFlags::IS_BROKEN);
        assert_unsheared(&released);

        let later = plasticity(&mut flags, &mut parameters(), &small);
        if initial.contains(permanent) {
            assert_unsheared(&later);
        } else {
            assert_eq!(later, small);
        }
    }
}

fn assert_unsheared(position_gradient: &Matrix3<T>) {
    assert_relative_norm_close(
        &Matrix3::identity(),
        &(position_gradient.transpose() * position_gradient),
        TOLERANCE,
    );
}
