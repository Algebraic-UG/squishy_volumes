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

use super::*;

#[test]
fn clears_every_word() {
    let mut context = get_shared_context();
    assert_eq!(run(&mut context, &[7; 1000]), [0; 1000]);
}

#[test]
fn is_skipped_after_the_frame_time_is_reached() {
    let mut context = get_shared_context();
    context.set_status(GpuStatus::reached_frame_time()).unwrap();
    assert_eq!(run(&mut context, &[7; 1000]), [7; 1000]);
}

fn run(context: &mut GpuContext, words: &[u32]) -> Vec<u32> {
    let clear_buffer = ClearBuffer::new(
        context,
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: 5.try_into().unwrap(),
        },
    )
    .unwrap();
    let buffer = Allocation::new(context.device(), "words", words).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());
    clear_buffer
        .record(
            context,
            &mut (&mut encoder).into(),
            Input {
                buffer: buffer.clone(),
            },
            Parameters,
        )
        .unwrap();

    let download = DownloadToHost::new(context, buffer);
    download.copy(&mut encoder);
    context.queue().submit([encoder.finish()]);
    let download = download.prep();
    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    download.to_vec().unwrap()
}
