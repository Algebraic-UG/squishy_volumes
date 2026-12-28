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
    fluid_plasticity, sand_plasticity,
    test_data::{
        assert_relative_norm_close, test_general_deformations, test_nearly_pure_compressions,
        test_pure_compressions, test_pure_expansions,
    },
};

use super::*;

const TOLERANCE: T = 8. * T::EPSILON;

#[test]
fn decomposes_to_machine_precision() {
    for deformation in [
        test_general_deformations(),
        test_pure_compressions(),
        test_nearly_pure_compressions(),
        test_pure_expansions(),
    ]
    .concat()
    {
        let position_gradient = deformation.position_gradient();
        let svd = Svd::new(&position_gradient);

        assert_relative_norm_close(&position_gradient, &svd.recompose(), TOLERANCE);
        for orthogonal in [svd.u, svd.v_t] {
            assert_relative_norm_close(
                &Matrix3::identity(),
                &(orthogonal.transpose() * orthogonal),
                TOLERANCE,
            );
        }
    }
}

#[test]
fn plasticity_keeps_undeformed_particles_undeformed() {
    let undeformed = Matrix3::identity();

    assert_eq!(
        sand_plasticity(1., 1., 0., &mut 0., &undeformed),
        undeformed
    );
    assert_eq!(fluid_plasticity(&undeformed), undeformed);
}

#[test]
fn repeated_fluid_plasticity_keeps_the_volume() {
    for deformation in test_general_deformations() {
        let position_gradient = deformation.position_gradient();
        let mut projected = position_gradient;
        for _ in 0..1000 {
            projected = fluid_plasticity(&projected);
        }
        let volume_change = projected.determinant() / position_gradient.determinant() - 1.;
        assert!(
            volume_change.abs() < 1000. * T::EPSILON / 4.,
            "{deformation:?} changed its volume by {volume_change}"
        );
    }
}
