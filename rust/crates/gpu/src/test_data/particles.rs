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

use std::iter::repeat;

use nalgebra::{Matrix1x3, Matrix3, Matrix4x3, Vector3, Vector4, stack};
use rand::{RngExt, SeedableRng as _, rngs::ChaCha8Rng};
use squishy_volumes_util::{Aabb, ParticleFlags, ParticleParameters};

use crate::{Goal, PositionAndColliderBits};

pub struct TestParticles {
    pub particle_flags: Vec<ParticleFlags>,
    pub particle_parameters: Vec<ParticleParameters>,
    pub particle_goals: Vec<Goal>,
    pub particle_positions_and_collider_bits: Vec<PositionAndColliderBits>,
    pub particle_position_gradients: Vec<Matrix4x3<f32>>,
    pub particle_velocities: Vec<Vector4<f32>>,
    pub particle_velocity_gradients: Vec<Matrix4x3<f32>>,
}

pub enum ParticleSampling {
    Random,
    Neat(f32),
}

pub fn test_position_gradients_random(n: usize) -> Vec<Matrix3<f32>> {
    use rand::prelude::*;
    use rand::rngs::ChaCha8Rng;

    let mut tmp = Vec::new();

    let mut rng = ChaCha8Rng::seed_from_u64(42);
    let mut position_gradient;
    for _ in 0..n {
        loop {
            position_gradient = Matrix3::from_fn(|_, _| rng.random::<f32>());
            let d = position_gradient.determinant().abs();
            if d > 1e-1 && d < 1e+1 {
                break;
            }
        }

        if position_gradient.determinant() < 0. {
            position_gradient *= -1.;
        }
        tmp.push(position_gradient);
    }

    tmp
}

pub fn test_velocity_gradients_random(n: usize) -> Vec<Matrix4x3<f32>> {
    use rand::prelude::*;
    use rand::rngs::ChaCha8Rng;
    let mut rng = ChaCha8Rng::seed_from_u64(42);

    #[allow(clippy::toplevel_ref_arg)]
    (0..n)
        .map(|_| {
            stack![
                Matrix3::new(
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                );
                Matrix1x3::zeros()
            ]
        })
        .collect()
}

pub fn test_lame_parameters<T: rand::Rng>(
    rng: &mut T,
) -> impl Iterator<Item = ParticleParameters> + use<'_, T> {
    squishy_volumes_util::test_lame_parameters().map(|[youngs_modulus, poissons_ratio]| {
        ParticleParameters {
            density: rng.random_range(100.0..10000.0),
            initial_size: rng.random_range(0.25..1.),
            youngs_modulus,
            poissons_ratio,
            ..Default::default()
        }
    })
}

pub fn test_inviscid_parameters(
    rng: &mut impl rand::Rng,
) -> impl Iterator<Item = ParticleParameters> {
    squishy_volumes_util::test_inviscid_parameters().map(|(bulk_modulus, exponent)| {
        ParticleParameters {
            density: rng.random_range(100.0..10000.0),
            initial_size: rng.random_range(0.25..1.),
            exponent,
            bulk_modulus,
            ..Default::default()
        }
    })
}

impl TestParticles {
    pub fn new(num_particles: usize, aabb: Aabb<Vector3<f32>>, sampling: ParticleSampling) -> Self {
        let mut rng = ChaCha8Rng::seed_from_u64(33);
        let (particle_parameters, particle_flags) = test_lame_parameters(&mut rng)
            .collect::<Vec<_>>()
            .into_iter()
            .zip(repeat(ParticleFlags::IS_SOLID | ParticleFlags::IS_ACTIVE))
            .chain(
                test_inviscid_parameters(&mut rng)
                    .zip(repeat(ParticleFlags::IS_FLUID | ParticleFlags::IS_ACTIVE)),
            )
            .collect::<Vec<_>>()
            .into_iter()
            .cycle()
            .take(num_particles)
            .unzip();

        let particle_goals = vec![
            Goal {
                position: Vector3::zeros(),
                stiffness: 0.,
            };
            num_particles
        ];
        let particle_positions_and_collider_bits = match sampling {
            ParticleSampling::Random => (0..num_particles)
                .map(|_| PositionAndColliderBits {
                    position: Vector3::new(
                        rng.random_range(-10.0..10.),
                        rng.random_range(-10.0..10.),
                        rng.random_range(-10.0..10.),
                    ),
                    collider_bits: rng.random(),
                })
                .collect(),
            ParticleSampling::Neat(spacing) => {
                let (count, it) = aabb.lattice(spacing);
                assert!(count > num_particles);
                it.take(num_particles)
                    .map(|position| PositionAndColliderBits {
                        position,
                        collider_bits: rng.random(),
                    })
                    .collect()
            }
        };

        #[allow(clippy::toplevel_ref_arg)]
        let particle_position_gradients = test_position_gradients_random(num_particles)
            .into_iter()
            .map(|m| stack![m; Matrix1x3::zeros()])
            .collect::<Vec<_>>();

        let particle_velocities = (0..num_particles)
            .map(|_| {
                Vector4::new(
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    rng.random_range(-1.0..1.),
                    0.,
                )
            })
            .collect::<Vec<_>>();
        let particle_velocity_gradients = test_velocity_gradients_random(num_particles);

        Self {
            particle_flags,
            particle_parameters,
            particle_goals,
            particle_positions_and_collider_bits,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
        }
    }
}
