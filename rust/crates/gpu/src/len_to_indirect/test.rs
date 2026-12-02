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

use rand::{RngExt as _, SeedableRng as _, rngs::ChaCha8Rng};

use crate::{Error, GpuStatus, ShaderError};

use super::*;

fn check(
    settings @ Settings {
        workgroup_size,
        dispatch_limit,
    }: Settings,
    numbers: &[u32],
) -> Indirect {
    let len = numbers.iter().sum();

    let indirect = Indirect::new(DispatchSettings {
        workgroup_size,
        dispatch_limit,
        len,
    });

    assert_eq!(vec![indirect], run(settings, len),);
    indirect
}

#[test]
fn test_simple() {
    let workgroup_size = 64.try_into().unwrap();
    let dispatch_limit = 4.try_into().unwrap();

    let numbers = [0, 1, 1, 1, 1, 1, 0, 1, 1, 1];
    check(
        Settings {
            workgroup_size,
            dispatch_limit,
        },
        &numbers,
    );
}

#[test]
fn test_random() {
    let workgroup_size = 64.try_into().unwrap();
    let dispatch_limit = 4.try_into().unwrap();

    let numbers: Vec<u32> = ChaCha8Rng::seed_from_u64(42)
        .random_iter::<bool>()
        .map(|bit| if bit { 1 } else { 0 })
        .take(10000)
        .collect();
    check(
        Settings {
            workgroup_size,
            dispatch_limit,
        },
        &numbers,
    );
}

#[test]
fn edge_lengths() {
    let settings = Settings {
        workgroup_size: 64.try_into().unwrap(),
        dispatch_limit: 4.try_into().unwrap(),
    };

    for len in [0, 1, 63, 64, 65, 256, 257, 1024, 1025, 4096] {
        let indirect = check(settings, &[len]);
        assert!(indirect.workgroup_count() * settings.workgroup_size.get() >= len);
    }

    assert!(check(settings, &[257]).y > 1);
    assert!(check(settings, &[1025]).z > 1);
}

#[test]
fn limit_exceeded_is_reported() {
    let len = 100;
    let (indirect, status) = run_with_limit(
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: 4.try_into().unwrap(),
        },
        len,
        len - 1,
    );
    assert_eq!(
        indirect,
        [Indirect {
            x: 0,
            y: 0,
            z: 0,
            len
        }]
    );
    assert!(matches!(
        status.to_result(&get_shared_context()),
        Err(Error::Shader {
            source: ShaderError::IndirectLimitExceeded,
            ..
        })
    ));
}

fn run(settings: Settings, len: u32) -> Vec<Indirect> {
    let (indirect, status) = run_with_limit(settings, len, len);
    assert!(status.to_result(&get_shared_context()).is_ok());
    indirect
}

fn run_with_limit(settings: Settings, len: u32, limit: u32) -> (Vec<Indirect>, GpuStatus) {
    let mut context = get_shared_context();

    let input = Input::new(context.device(), len).unwrap();
    let indirect = input.indirect.clone();
    let len_to_indirect = LenToIndirect::new(&mut context, settings).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());
    let Output = len_to_indirect
        .record(
            &mut context,
            &mut (&mut encoder).into(),
            input,
            Parameters { limit },
        )
        .unwrap();

    let downloads = DownloadsToHost::new(&context, [indirect, context.status()]);
    downloads.copy(&mut encoder);

    context.queue().submit([encoder.finish()]);
    let downloads = downloads.prep();
    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    let [indirect, status] = downloads.try_into().unwrap();
    (indirect.to_vec().unwrap(), status.to_vec().unwrap()[0])
}
