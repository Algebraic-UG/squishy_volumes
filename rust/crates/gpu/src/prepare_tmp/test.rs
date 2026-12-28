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

use itertools::Itertools as _;
use nalgebra::{Matrix1x3, Matrix3, Vector3, stack};
use rand::{RngExt as _, SeedableRng as _, rngs::ChaCha8Rng};

use squishy_volumes_util::{
    plasticity,
    test_data::{assert_relative_norm_close, test_general_deformations},
};

use crate::test_data::{
    test_inviscid_parameters, test_lame_parameters, test_position_gradients_random,
};

use super::*;

fn check(settings: Settings, input_data: InputData) {
    let cpu_particle_tmp = prepare_tmp_on_cpu(settings.grid_node_size, input_data.clone());
    let gpu_particle_tmp = run(settings, input_data);

    for (cpu, gpu) in cpu_particle_tmp.into_iter().zip(gpu_particle_tmp) {
        check_iters_by_norm(cpu.iter(), gpu.iter());
    }
}

#[test]
fn test_single_undeformed() {
    let workgroup_size = 64.try_into().unwrap();
    let dispatch_limit = (u16::MAX as u32).try_into().unwrap();
    let grid_node_size = 1.;
    let time_step = 0.001;
    let settings = Settings {
        workgroup_size,
        dispatch_limit,
        grid_node_size,
    };

    check(
        settings,
        InputData {
            time_step,
            particle_flags: &[ParticleFlags::IS_SOLID | ParticleFlags::IS_ACTIVE],
            particle_parameters: &[ParticleParameters::default()],
            particle_positions_and_collider_bits: &[PositionAndColliderBits {
                position: Vector3::zeros(),
                collider_bits: 0,
            }],
            #[allow(clippy::toplevel_ref_arg)]
            particle_position_gradients: &[stack![
                Matrix3::identity();
                Matrix1x3::zeros()
            ]],
            particle_velocities: &[Vector4::zeros()],
            #[allow(clippy::toplevel_ref_arg)]
            particle_velocity_gradients: &[stack![
                Matrix3::zeros();
                Matrix1x3::zeros()
            ]],
        },
    );
}

#[test]
fn test_many_random_props() {
    let workgroup_size = 64.try_into().unwrap();
    let dispatch_limit = (u16::MAX as u32).try_into().unwrap();
    let grid_node_size = 1.;
    let time_step = 0.001;
    let settings = Settings {
        workgroup_size,
        dispatch_limit,
        grid_node_size,
    };

    let positions = many_positions();
    let n = positions.len();
    let positions_and_collider_bits = positions
        .into_iter()
        .zip(COLLIDER_BIT_PATTERNS.into_iter().cycle())
        .map(|(position, collider_bits)| PositionAndColliderBits {
            position: position.xyz(),
            collider_bits,
        })
        .collect::<Vec<_>>();

    let mut rng = ChaCha8Rng::seed_from_u64(42);

    let (particle_parameters, particle_flags): (Vec<_>, Vec<_>) = test_lame_parameters(&mut rng)
        .zip(repeat(ParticleFlags::IS_SOLID | ParticleFlags::IS_ACTIVE))
        .collect::<Vec<_>>()
        .into_iter()
        .chain(
            (test_inviscid_parameters(&mut rng))
                .zip(repeat(ParticleFlags::IS_FLUID | ParticleFlags::IS_ACTIVE))
                .collect::<Vec<_>>(),
        )
        .cycle()
        .take(n)
        .unzip();

    #[allow(clippy::toplevel_ref_arg)]
    let position_gradients = test_position_gradients_random(n)
        .into_iter()
        .map(|m| stack![m; Matrix1x3::zeros()])
        .collect::<Vec<_>>();
    let velocities = (0..n)
        .map(|_| {
            Vector4::new(
                rng.random_range(-1.0..1.),
                rng.random_range(-1.0..1.),
                rng.random_range(-1.0..1.),
                0.,
            )
        })
        .collect::<Vec<_>>();
    #[allow(clippy::toplevel_ref_arg)]
    let velocity_gradients = (0..n)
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
        .collect::<Vec<_>>();

    check(
        settings,
        InputData {
            time_step,
            particle_flags: &particle_flags,
            particle_parameters: &particle_parameters,
            particle_positions_and_collider_bits: &positions_and_collider_bits,
            particle_position_gradients: &position_gradients,
            particle_velocities: &velocities,
            particle_velocity_gradients: &velocity_gradients,
        },
    );
}

fn run(settings: Settings, input_data: InputData<'_>) -> Vec<Matrix4<f32>> {
    let mut context = get_shared_context();

    let input = Input::new(context.device(), input_data).unwrap();
    let prepare_tmp = PrepareTmp::new(&mut context, settings).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());

    let Output { particle_tmp } = prepare_tmp
        .record(&mut context, &mut (&mut encoder).into(), input, Parameters)
        .unwrap();

    let download = DownloadToHost::new(&context, particle_tmp);
    download.copy(&mut encoder);

    context.queue().submit([encoder.finish()]);

    let download = download.prep();

    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    download.to_vec().unwrap()
}

#[test]
fn plasticity_matches_the_cpu() {
    let solid = ParticleFlags::IS_SOLID | ParticleFlags::IS_ACTIVE;
    let damage = solid | ParticleFlags::USE_DAMAGE;
    let permanent = damage | ParticleFlags::DAMAGE_IS_PERMANENT;
    let particle_flags = [
        solid,
        solid | ParticleFlags::USE_SAND_ALPHA,
        ParticleFlags::IS_FLUID | ParticleFlags::IS_ACTIVE,
        damage,
        damage | ParticleFlags::USE_SAND_ALPHA,
        permanent,
    ];
    let (flags, (parameters, deformations)): (Vec<_>, (Vec<_>, Vec<_>)) = particle_flags
        .into_iter()
        .cartesian_product([0.1, 1., 100.])
        .cartesian_product(test_general_deformations())
        .map(|((flags, failure_strain), deformation)| {
            let parameters = ParticleParameters {
                failure_strain,
                volume_gain: 0.1,
                ..Default::default()
            };
            (flags, (parameters, deformation.position_gradient()))
        })
        .unzip();
    let n = flags.len();

    let mut context = get_shared_context();
    let input = Input::new(
        context.device(),
        InputData {
            time_step: 0.001,
            particle_flags: &flags,
            particle_parameters: &parameters,
            particle_positions_and_collider_bits: &vec![
                PositionAndColliderBits {
                    position: Vector3::zeros(),
                    collider_bits: 0,
                };
                n
            ],
            particle_position_gradients: &deformations
                .iter()
                .map(|m| m.insert_row(3, 0.))
                .collect::<Vec<_>>(),
            particle_velocities: &vec![Vector4::zeros(); n],
            particle_velocity_gradients: &vec![Matrix4x3::zeros(); n],
        },
    )
    .unwrap();
    let settings = Settings {
        workgroup_size: 64.try_into().unwrap(),
        dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
        grid_node_size: 1.,
    };
    let download_flags = DownloadToHost::new(&context, input.particle_flags.clone());
    let download_parameters = DownloadToHost::new(&context, input.particle_parameters.clone());
    let download_deformations =
        DownloadToHost::new(&context, input.particle_position_gradients.clone());
    let prepare_tmp = PrepareTmp::new(&mut context, settings).unwrap();
    let mut encoder = context.device().create_command_encoder(&Default::default());
    prepare_tmp
        .record(&mut context, &mut (&mut encoder).into(), input, Parameters)
        .unwrap();
    download_flags.copy(&mut encoder);
    download_parameters.copy(&mut encoder);
    download_deformations.copy(&mut encoder);
    context.queue().submit([encoder.finish()]);
    let download_flags = download_flags.prep();
    let download_parameters = download_parameters.prep();
    let download_deformations = download_deformations.prep();
    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();
    let gpu_flags: Vec<ParticleFlags> = download_flags.to_vec().unwrap();
    let gpu_parameters: Vec<ParticleParameters> = download_parameters.to_vec().unwrap();
    let gpu_deformations: Vec<Matrix4x3<f32>> = download_deformations.to_vec().unwrap();

    for i in 0..n {
        let mut cpu_flags = flags[i];
        let mut cpu_parameters = parameters[i];
        let cpu = plasticity(&mut cpu_flags, &mut cpu_parameters, &deformations[i]);
        assert_eq!(cpu_flags, gpu_flags[i], "particle {i}");
        let (cpu_gain, gpu_gain) = (cpu_parameters.volume_gain, gpu_parameters[i].volume_gain);
        assert!(
            (cpu_gain - gpu_gain).abs() < 1e-3,
            "particle {i}: {cpu_gain} {gpu_gain}"
        );
        let gpu = gpu_deformations[i].fixed_view::<3, 3>(0, 0).into_owned();
        assert_relative_norm_close(&cpu, &gpu, 1e-3);
    }
}
