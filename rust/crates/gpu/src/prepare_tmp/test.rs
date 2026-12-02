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

use nalgebra::{Matrix1x3, Matrix3, Vector3, stack};
use rand::{RngExt as _, SeedableRng as _, rngs::ChaCha8Rng};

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
