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

use approx::assert_relative_eq;
use nalgebra::{Matrix1x3, Matrix3, stack};
use rand::{RngExt as _, SeedableRng as _, rngs::ChaCha8Rng};

use crate::{
    Error, GpuStatus, ShaderError,
    test_data::{test_inviscid_parameters, test_lame_parameters, test_position_gradients_random},
};

use squishy_volumes_util::limit_time_step_by_growth;

use super::*;

struct GpuResult {
    time_step: f32,
    status: GpuStatus,
}

fn expected_time_step(
    Settings {
        grid_node_size,
        max_time_step,
        ..
    }: &Settings,
    input_data: &InputData,
    Parameters {
        time_step_by_collider,
    }: &Parameters,
) -> f32 {
    let particle_limit = time_step_limits_on_cpu(
        *grid_node_size,
        limit_time_step_per_particle::InputData {
            particle_flags: input_data.particle_flags,
            particle_parameters: input_data.particle_parameters,
            particle_position_gradients: input_data.particle_position_gradients,
            particle_velocities: input_data.particle_velocities,
            particle_velocity_gradients: input_data.particle_velocity_gradients,
        },
    )
    .into_iter()
    .reduce(|a, b| a.min(&b))
    .unwrap()
    .time_step();

    [
        *max_time_step,
        *time_step_by_collider,
        particle_limit,
        limit_time_step_by_growth(input_data.previous_time_step),
    ]
    .into_iter()
    .fold(f32::MAX, f32::min)
}

fn check(settings: Settings, input_data: InputData, parameters: Parameters) -> f32 {
    let expected_time_step = expected_time_step(&settings, &input_data, &parameters);

    let GpuResult { time_step, status } = run(settings, input_data, parameters);
    println!("time_step: {time_step:?}");

    assert!(status.to_result(&get_shared_context()).is_ok());
    assert_relative_eq!(
        expected_time_step,
        time_step,
        epsilon = 0.000001,
        max_relative = 0.001
    );
    time_step
}

fn settings(max_time_step: f32) -> Settings {
    Settings {
        workgroup_size: 64.try_into().unwrap(),
        dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
        grid_node_size: 1.,
        max_time_step,
    }
}

const SINGLE_UNDEFORMED_FLAGS: [ParticleFlags; 1] =
    [ParticleFlags::IS_SOLID.union(ParticleFlags::IS_ACTIVE)];
const SINGLE_UNDEFORMED_VELOCITIES: [Vector4<f32>; 1] = [Vector4::new(0., 0., 0., 0.)];

fn single_undeformed_parameters() -> [ParticleParameters; 1] {
    [ParticleParameters {
        density: 1.,
        initial_size: 1.,
        youngs_modulus: 1000.,
        ..Default::default()
    }]
}

#[allow(clippy::toplevel_ref_arg)]
fn single_undeformed_gradients() -> ([Matrix4x3<f32>; 1], [Matrix4x3<f32>; 1]) {
    (
        [stack![Matrix3::identity(); Matrix1x3::zeros()]],
        [stack![Matrix3::zeros(); Matrix1x3::zeros()]],
    )
}

fn check_single_undeformed(
    settings: Settings,
    previous_time_step: Option<f32>,
    parameters: Parameters,
) -> f32 {
    let particle_parameters = single_undeformed_parameters();
    let (particle_position_gradients, particle_velocity_gradients) = single_undeformed_gradients();
    check(
        settings,
        InputData {
            particle_flags: &SINGLE_UNDEFORMED_FLAGS,
            particle_parameters: &particle_parameters,
            particle_position_gradients: &particle_position_gradients,
            particle_velocities: &SINGLE_UNDEFORMED_VELOCITIES,
            particle_velocity_gradients: &particle_velocity_gradients,
            previous_time_step,
        },
        parameters,
    )
}

#[test]
fn single_undeformed() {
    check_single_undeformed(
        settings(1.),
        None,
        Parameters {
            time_step_by_collider: f32::MAX,
        },
    );
}

#[test]
fn growth_is_capped_by_previous_time_step() {
    let previous_time_step = 0.0001;
    let time_step = check_single_undeformed(
        settings(1.),
        Some(previous_time_step),
        Parameters {
            time_step_by_collider: f32::MAX,
        },
    );
    assert_eq!(time_step, previous_time_step * TIME_STEP_GROWTH_FACTOR);
}

#[test]
fn shrinking_is_not_capped_by_previous_time_step() {
    let previous_time_step = 0.5;
    let time_step_by_collider = 0.0003;
    let time_step = check_single_undeformed(
        settings(1.),
        Some(previous_time_step),
        Parameters {
            time_step_by_collider,
        },
    );
    assert_eq!(time_step, time_step_by_collider);
}

#[test]
fn clamped_by_max_time_step() {
    let max_time_step = 0.001;
    let time_step = check_single_undeformed(
        settings(max_time_step),
        None,
        Parameters {
            time_step_by_collider: f32::MAX,
        },
    );
    assert_eq!(time_step, max_time_step);
}

#[test]
fn limited_by_collider() {
    let time_step_by_collider = 0.0003;
    let time_step = check_single_undeformed(
        settings(1.),
        None,
        Parameters {
            time_step_by_collider,
        },
    );
    assert_eq!(time_step, time_step_by_collider);
}

#[test]
fn zero_time_step_is_reported() {
    let particle_parameters = single_undeformed_parameters();
    let (particle_position_gradients, particle_velocity_gradients) = single_undeformed_gradients();
    let GpuResult { status, .. } = run(
        settings(1.),
        InputData {
            particle_flags: &SINGLE_UNDEFORMED_FLAGS,
            particle_parameters: &particle_parameters,
            particle_position_gradients: &particle_position_gradients,
            particle_velocities: &SINGLE_UNDEFORMED_VELOCITIES,
            particle_velocity_gradients: &particle_velocity_gradients,
            previous_time_step: None,
        },
        Parameters {
            time_step_by_collider: 0.,
        },
    );
    assert!(matches!(
        status.to_result(&get_shared_context()),
        Err(Error::Shader {
            source: ShaderError::TimeStepZero,
            ..
        })
    ));
}

#[test]
fn many_random_props() {
    let positions = many_positions();
    let n = positions.len();

    let mut rng = ChaCha8Rng::seed_from_u64(42);

    let (particle_parameters, particle_flags): (Vec<_>, Vec<_>) = test_lame_parameters(&mut rng)
        .zip(repeat(ParticleFlags::IS_SOLID | ParticleFlags::IS_ACTIVE))
        .collect::<Vec<_>>()
        .into_iter()
        .chain(
            test_inviscid_parameters(&mut rng)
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
        settings(1.),
        InputData {
            particle_flags: &particle_flags,
            particle_parameters: &particle_parameters,
            particle_position_gradients: &position_gradients,
            particle_velocities: &velocities,
            particle_velocity_gradients: &velocity_gradients,
            previous_time_step: None,
        },
        Parameters {
            time_step_by_collider: f32::MAX,
        },
    );
}

fn run(settings: Settings, input_data: InputData<'_>, parameters: Parameters) -> GpuResult {
    let mut context = get_shared_context();

    let input = Input::new(context.device(), settings.clone(), input_data).unwrap();
    let limit_time_step = LimitTimeStep::new(&mut context, settings).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());

    let Output { time_step } = limit_time_step
        .record(&mut context, &mut (&mut encoder).into(), input, parameters)
        .unwrap();

    let downloads = DownloadsToHost::new(&context, [time_step, context.status()]);
    downloads.copy(&mut encoder);

    context.queue().submit([encoder.finish()]);

    let downloads = downloads.prep();

    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    let [time_step, status] = downloads.try_into().unwrap();

    GpuResult {
        time_step: time_step.to_vec().unwrap()[0],
        status: status.to_vec().unwrap()[0],
    }
}
