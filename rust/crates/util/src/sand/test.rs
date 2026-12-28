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

use itertools::Itertools as _;

use crate::{
    ParticleParameters,
    test_data::{
        PrincipalDeformation, SandPlasticityCase, assert_relative_close,
        assert_relative_norm_close, sand_expansion_cases, sand_frictionless_compression_cases,
        sand_nearly_pure_compression_cases, sand_plastic_multiplier, sand_pure_compression_cases,
        test_general_deformations, test_nearly_pure_compressions, test_pure_compressions,
        test_pure_expansions, test_shear_stiff_parameters,
    },
};

use super::*;

const RELATIVE_TOLERANCE: T = 1e-4;

fn check(cases: &[SandPlasticityCase]) {
    for SandPlasticityCase {
        parameters,
        position_gradient,
        expected,
    } in cases
    {
        let actual = sand_plasticity(
            parameters.mu(),
            parameters.lambda(),
            parameters.sand_alpha,
            &mut 0.,
            position_gradient,
        );
        assert_relative_norm_close(expected, &actual, RELATIVE_TOLERANCE);
    }
}

#[test]
fn pure_compression_is_unchanged() {
    check(&sand_pure_compression_cases());
}

#[test]
fn nearly_pure_compression_is_unchanged() {
    check(&sand_nearly_pure_compression_cases());
}

#[test]
fn frictionless_compression_loses_shear() {
    check(&sand_frictionless_compression_cases());
}

#[test]
fn expansion_becomes_rotation() {
    check(&sand_expansion_cases());
}

fn sand_parameters() -> impl Iterator<Item = ParticleParameters> {
    test_shear_stiff_parameters().flat_map(|parameters| {
        [0., 0.3, 1.].map(|sand_alpha| ParticleParameters {
            sand_alpha,
            ..parameters
        })
    })
}

fn deformations() -> Vec<PrincipalDeformation> {
    [
        test_general_deformations(),
        test_pure_compressions(),
        test_nearly_pure_compressions(),
        test_pure_expansions(),
    ]
    .concat()
}

fn project(parameters: &mut ParticleParameters, position_gradient: &Matrix3<T>) -> Matrix3<T> {
    sand_plasticity(
        parameters.mu(),
        parameters.lambda(),
        parameters.sand_alpha,
        &mut parameters.volume_gain,
        position_gradient,
    )
}

#[test]
fn compression_outside_the_cone_lands_on_its_surface() {
    for mut parameters in sand_parameters() {
        for deformation in deformations() {
            let is_compressed = deformation.hencky_strain().sum() < 0.;
            let is_outside = sand_plastic_multiplier(&parameters, &deformation) > 0.;
            if !(is_compressed && is_outside) {
                continue;
            }
            let position_gradient = deformation.position_gradient();
            let projected = project(&mut parameters, &position_gradient);
            let projected_deformation = PrincipalDeformation::from_position_gradient(&projected);

            let strain_magnitude = deformation.hencky_strain().norm();
            let distance_to_surface = sand_plastic_multiplier(&parameters, &projected_deformation);
            assert!(
                distance_to_surface.abs() <= RELATIVE_TOLERANCE * strain_magnitude,
                "{deformation:?} ends at {distance_to_surface} from the cone surface"
            );
            assert_relative_close(
                position_gradient.determinant(),
                projected.determinant(),
                RELATIVE_TOLERANCE,
            );
            assert_relative_norm_close(
                &deformation.rotation(),
                &projected_deformation.rotation(),
                RELATIVE_TOLERANCE,
            );
        }
    }
}

#[test]
fn return_mapping_is_idempotent() {
    for parameters in sand_parameters() {
        for deformation in deformations() {
            let mut parameters = parameters;
            let once = project(&mut parameters, &deformation.position_gradient());
            let volume_gain = parameters.volume_gain;
            let twice = project(&mut parameters, &once);
            assert_relative_norm_close(&once, &twice, RELATIVE_TOLERANCE);
            assert!((parameters.volume_gain - volume_gain).abs() <= RELATIVE_TOLERANCE);
        }
    }
}

#[test]
fn compression_is_only_resisted_below_the_initial_volume() {
    let volume_strains = [0.3, 0.2, -0.4, 0.5, -0.5, -0.05, -0.1, 0.1, 0.4, -0.6];
    let sheared = Matrix3::new(1.1, 0.2, 0., 0., 1., 0., 0., 0., 1. / 1.1);
    for (parameters, volume_preserving) in
        sand_parameters().cartesian_product([Matrix3::identity(), sheared])
    {
        let mut parameters = parameters;
        let mut position_gradient = Matrix3::identity();
        let mut volumetric_strain = 0.;
        for volume_strain in volume_strains {
            let deformation = volume_preserving * T::exp(volume_strain / 3.);
            position_gradient = project(&mut parameters, &(deformation * position_gradient));
            volumetric_strain += volume_strain;

            let elastic_strain = position_gradient.determinant().ln();
            assert!((elastic_strain - volumetric_strain.min(0.)).abs() <= RELATIVE_TOLERANCE);
            assert!(
                (parameters.volume_gain - volumetric_strain.max(0.)).abs() <= RELATIVE_TOLERANCE
            );
        }
    }
}
