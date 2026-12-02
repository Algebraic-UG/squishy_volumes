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

use crate::test_data::test_position_gradients_random;

use super::*;
use nalgebra::{Matrix1x3, Matrix3, Vector3, stack};
use rand::{RngExt as _, SeedableRng as _, rngs::ChaCha8Rng};

fn check(settings: Settings, input_data: InputData) {
    let gpu_output = run(settings, input_data.clone());
    let cpu_output = collect_on_cpu(settings.grid_node_size, input_data.time_step, input_data);

    println!("checking positions");
    for (cpu, gpu) in cpu_output
        .particle_positions_and_collider_bits
        .into_iter()
        .zip(gpu_output.particle_positions_and_collider_bits)
    {
        check_iters(cpu.position.iter(), gpu.position.iter());
    }

    println!("checking position gradients");
    for (cpu, gpu) in cpu_output
        .particle_position_gradients
        .into_iter()
        .zip(gpu_output.particle_position_gradients)
    {
        check_iters(
            cpu.fixed_view::<3, 3>(0, 0).iter(),
            gpu.fixed_view::<3, 3>(0, 0).iter(),
        );
    }

    println!("checking velocities");
    for (cpu, gpu) in cpu_output
        .particle_velocities
        .into_iter()
        .zip(gpu_output.particle_velocities)
    {
        check_iters(cpu.xyz().iter(), gpu.xyz().iter());
    }

    println!("checking velocity gradients");
    for (cpu, gpu) in cpu_output
        .particle_velocity_gradients
        .into_iter()
        .zip(gpu_output.particle_velocity_gradients)
    {
        check_iters(
            cpu.fixed_view::<3, 3>(0, 0).iter(),
            gpu.fixed_view::<3, 3>(0, 0).iter(),
        );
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
        table_tries: 50,
    };

    let node_ids = [
        Vector3::new(0, 0, 0),
        Vector3::new(0, 0, 1),
        Vector3::new(0, 0, 2),
        Vector3::new(0, 1, 0),
        Vector3::new(0, 1, 1),
        Vector3::new(0, 1, 2),
        Vector3::new(0, 2, 0),
        Vector3::new(0, 2, 1),
        Vector3::new(0, 2, 2),
        Vector3::new(1, 0, 0),
        Vector3::new(1, 0, 1),
        Vector3::new(1, 0, 2),
        Vector3::new(1, 1, 0),
        Vector3::new(1, 1, 1),
        Vector3::new(1, 1, 2),
        Vector3::new(1, 2, 0),
        Vector3::new(1, 2, 1),
        Vector3::new(1, 2, 2),
        Vector3::new(2, 0, 0),
        Vector3::new(2, 0, 1),
        Vector3::new(2, 0, 2),
        Vector3::new(2, 1, 0),
        Vector3::new(2, 1, 1),
        Vector3::new(2, 1, 2),
        Vector3::new(2, 2, 0),
        Vector3::new(2, 2, 1),
        Vector3::new(2, 2, 2),
    ];
    let node_ids_and_collider_bits = node_ids
        .into_iter()
        .map(|node_id| NodeIdAndColliderBits {
            node_id,
            collider_bits: 0,
        })
        .collect::<Vec<_>>();
    let node_momentums = vec![Vector4::zeros(); 27];

    check(
        settings,
        InputData {
            time_step,
            node_ids_and_collider_bits: &node_ids_and_collider_bits,
            node_momentums: &node_momentums,
            particle_flags: &[Default::default()],
            particle_positions_and_collider_bits: &[PositionAndColliderBits {
                position: Vector3::repeat(0.6),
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
    let grid_node_size = 0.5;
    let time_step = 0.001;
    let settings = Settings {
        workgroup_size,
        dispatch_limit,
        grid_node_size,
        table_tries: 50,
    };

    let positions = many_positions();
    let n = positions.len();
    let particle_flags = vec![Default::default(); n];
    let positions_and_collider_bits = positions
        .into_iter()
        .zip(COLLIDER_BIT_PATTERNS.into_iter().cycle())
        .map(|(position, collider_bits)| PositionAndColliderBits {
            position: position.xyz(),
            collider_bits,
        })
        .collect::<Vec<_>>();

    let mut rng = ChaCha8Rng::seed_from_u64(42);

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

    let node_ids_and_collider_bits = get_node_set(grid_node_size, &positions_and_collider_bits)
        .into_iter()
        .collect::<Vec<_>>();
    let node_momentums = (0..node_ids_and_collider_bits.len())
        .map(|_| {
            Vector4::new(
                rng.random_range(-1.0..1.),
                rng.random_range(-1.0..1.),
                rng.random_range(-1.0..1.),
                rng.random_range(0.1..10.),
            )
        })
        .collect::<Vec<_>>();

    check(
        settings,
        collect::InputData {
            time_step,
            node_ids_and_collider_bits: &node_ids_and_collider_bits,
            node_momentums: &node_momentums,
            particle_flags: &particle_flags,
            particle_positions_and_collider_bits: &positions_and_collider_bits,
            particle_position_gradients: &position_gradients,
            particle_velocities: &velocities,
            particle_velocity_gradients: &velocity_gradients,
        },
    );
}

fn run(settings: Settings, input_data: InputData) -> OutputData {
    let mut context = get_shared_context();

    let input = Input::new(context.device(), input_data).unwrap();
    let particle_positions_and_collider_bits = input.particle_positions_and_collider_bits.clone();
    let particle_position_gradients = input.particle_position_gradients.clone();
    let particle_velocities = input.particle_velocities.clone();
    let particle_velocity_gradients = input.particle_velocity_gradients.clone();

    let collect = Collect::new(&mut context, settings).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());

    let Output = collect
        .record(&mut context, &mut (&mut encoder).into(), input, Parameters)
        .unwrap();

    let downloads = DownloadsToHost::new(
        &context,
        [
            particle_positions_and_collider_bits,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
        ],
    );
    downloads.copy(&mut encoder);
    context.queue().submit([encoder.finish()]);

    let downloads = downloads.prep();
    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    let [
        particle_positions_and_collider_bits,
        particle_position_gradients,
        particle_velocities,
        particle_velocity_gradients,
    ] = downloads.try_into().unwrap();

    OutputData {
        particle_positions_and_collider_bits: particle_positions_and_collider_bits
            .to_vec()
            .unwrap(),
        particle_position_gradients: particle_position_gradients.to_vec().unwrap(),
        particle_velocities: particle_velocities.to_vec().unwrap(),
        particle_velocity_gradients: particle_velocity_gradients.to_vec().unwrap(),
    }
}
