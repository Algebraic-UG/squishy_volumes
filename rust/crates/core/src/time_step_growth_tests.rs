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

use std::{borrow::Cow, num::NonZero};

use squishy_volumes_api::InputBulk;
use squishy_volumes_cpu::{CpuRunParameters, CpuState};
use squishy_volumes_file_frame::IoState;
use squishy_volumes_file_input::{
    BulkAttribute::Particles, FrameBulk, FrameBulkMeta, FrameBulkParticles as P, InputHeader,
    InputObject, InputObjectParticles, InputReader, write_test_input_frames,
};
use squishy_volumes_gpu::{GpuContext, GpuRunParameters, GpuState};
use squishy_volumes_util::{AnimatedGlobals, ParticleFlags as F, TIME_STEP_GROWTH_FACTOR};
use squishy_volumes_xpu::Harness;
use tempfile::TempDir;

use crate::initialization::initialize_io_state;

const FAST_SPEED: f32 = 100.;

fn bulk(object: &str, attribute: P, data: InputBulk<'static>) -> FrameBulk<'static> {
    FrameBulk {
        meta: FrameBulkMeta {
            object_name: object.to_string(),
            captured_attribute: Particles(attribute),
        },
        data,
    }
}

fn single_particle(object: &str, x: f32, velocity: [f32; 3]) -> [FrameBulk<'static>; 3] {
    let mask = (F::IS_SOLID | F::IS_FLUID | F::IS_ACTIVE).bits() as i32;
    let solid = (F::IS_SOLID | F::IS_ACTIVE).bits() as i32;
    let transform = [
        1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., x, 0., 0., 1.,
    ];
    [
        bulk(object, P::Flags, InputBulk::Ints(vec![mask, solid].into())),
        bulk(
            object,
            P::Transform,
            InputBulk::Floats(Cow::Owned(transform.to_vec())),
        ),
        bulk(
            object,
            P::Velocity,
            InputBulk::Floats(Cow::Owned(velocity.to_vec())),
        ),
    ]
}

fn record(directory: &TempDir) -> (IoState, InputReader) {
    let objects = ["fast", "resting"].map(|object| {
        let particles = InputObjectParticles {
            num_particles: 1,
            alembic_attributes: Default::default(),
        };
        (object.to_string(), InputObject::Particles(particles))
    });
    let first_frame = [
        single_particle("fast", 0., [FAST_SPEED, 0., 0.]),
        single_particle("resting", -10., [0.; 3]),
    ]
    .concat();
    let deactivate_fast = vec![bulk(
        "fast",
        P::Flags,
        InputBulk::Ints(vec![F::IS_ACTIVE.bits() as i32, 0].into()),
    )];
    let globals = AnimatedGlobals {
        gravity_z: 0.,
        ..Default::default()
    };
    let frames = [first_frame, deactivate_fast, vec![]].map(|bulks| (globals, bulks));
    let path = directory.path().join("input.bin");
    let mut input_reader = write_test_input_frames(path, InputHeader::test_input(objects), frames);
    (
        initialize_io_state(&harness(), &mut input_reader).unwrap(),
        input_reader,
    )
}

fn grown(mut time_step: f32, steps: u32) -> f32 {
    for _ in 0..steps {
        time_step *= TIME_STEP_GROWTH_FACTOR;
    }
    time_step
}

fn assert_time_step_grows_gradually(
    backend: &str,
    mut produce: impl FnMut() -> (Option<f32>, u32),
) -> f32 {
    let (time_step_with_fast, _) = produce();
    let time_step_with_fast = time_step_with_fast.unwrap();
    let (time_step_without_fast, substeps) = produce();
    assert_eq!(
        time_step_without_fast,
        Some(grown(time_step_with_fast, substeps)),
        "{backend}: {substeps} substeps"
    );
    time_step_with_fast
}

fn harness() -> Harness {
    Harness::new("test".to_string(), NonZero::new(1).unwrap())
}

fn cpu_time_step_with_fast() -> f32 {
    let directory = TempDir::new().unwrap();
    let (io_state, input_reader) = record(&directory);
    let mut cpu = CpuState::new(0, io_state, input_reader).unwrap();
    assert_time_step_grows_gradually("cpu", || {
        let parameters = CpuRunParameters {
            max_time_step: 1.,
            adaptive_time_steps: true,
            store_bvh: false,
            store_grid: false,
        };
        let (io_state, result) = cpu.produce_next_state(&harness(), parameters).unwrap();
        result.unwrap();
        (io_state.previous_time_step, cpu.last_frame_substeps())
    })
}

#[test]
fn cpu_time_step_grows_gradually_after_the_limit_rises() {
    let time_step_with_fast = cpu_time_step_with_fast();
    assert_eq!(time_step_with_fast, 0.5 * 0.5 / FAST_SPEED);
}

#[test]
fn gpu_time_step_grows_gradually_after_the_limit_rises() {
    let directory = TempDir::new().unwrap();
    let (io_state, input_reader) = record(&directory);
    let device = GpuContext::available_gpus().into_iter().next().unwrap();
    let mut gpu = GpuState::new(0, io_state, input_reader, device, &harness(), 1., None).unwrap();
    let time_step_with_fast = assert_time_step_grows_gradually("gpu", || {
        let parameters = GpuRunParameters {
            adaptive_time_steps: true,
            store_bvh: false,
            store_grid: false,
        };
        let (io_state, result) = gpu.produce_next_state(&harness(), parameters).unwrap();
        result.unwrap();
        (io_state.previous_time_step, gpu.last_frame_substeps())
    });
    assert_eq!(time_step_with_fast, cpu_time_step_with_fast());
}
