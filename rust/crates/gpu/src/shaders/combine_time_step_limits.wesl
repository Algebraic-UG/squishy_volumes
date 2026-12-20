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

import package::util::consts::F32_MAX;
import package::util::dispatch::get_global_index;
import package::util::status::TIME_STEP_ZERO;
import package::util::time_step_limits::TimeStepLimits;

@group(0) @binding(0)
var<storage, read_write> limits: TimeStepLimits;

@group(0) @binding(1)
var<storage, read_write> time_step: f32;

@group(0) @binding(2)
var<storage, read_write> status: atomic<u32>;

var<immediate> time_step_by_collider: f32;

override MAX_TIME_STEP: f32;
override TIME_STEP_GROWTH_FACTOR: f32;

override WORKGROUP_SIZE: u32;
override SHADER_ID: u32;

@compute @workgroup_size(WORKGROUP_SIZE)
fn main(
    @builtin(global_invocation_id) global_invocation_id: vec3<u32>,
    @builtin(num_workgroups) num_workgroups: vec3<u32>,
) {
    if is_error() {
        return;
    }
    let global_index = get_global_index(WORKGROUP_SIZE, num_workgroups, global_invocation_id);
    if global_index != 0 {
        return;
    }
    set_shader_id();

    let limit = min(
        min(limits.time_step_by_velocity, limits.time_step_by_deformation),
        min(limits.time_step_by_isolated, limits.time_step_by_sound),
    );
    let previous_time_step = time_step;
    let grown = min(previous_time_step, F32_MAX / TIME_STEP_GROWTH_FACTOR) * TIME_STEP_GROWTH_FACTOR;

    time_step = min(min(MAX_TIME_STEP, time_step_by_collider), min(limit, grown));

    if time_step == 0. {
        atomicOr(&status, TIME_STEP_ZERO);
    }
}

fn is_error() -> bool {
    return (atomicLoad(&status) & 0x0000FFFFu) != 0;
}

fn set_shader_id() {
    atomicAnd(&status, 0x0000FFFFu);
    atomicOr(&status, SHADER_ID << 16);
}
