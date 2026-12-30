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

import package::util::dispatch::get_global_index;
import package::util::particle_flags::{HAS_GOAL, IS_ACTIVE};
import package::util::animated_globals::AnimatedGlobals;
import package::util::goal::{Goal, GoalMotion};
import package::util::grid::PositionAndColliderBits;

@group(0) @binding(0)
var<storage, read_write> time_step: f32;

@group(0) @binding(1)
var<storage, read_write> globals: AnimatedGlobals;

@group(0) @binding(2)
var<storage, read_write> particle_flags: array<u32>;

@group(0) @binding(3)
var<storage, read_write> particle_positions_and_collider_bits: array<PositionAndColliderBits>;

@group(0) @binding(4)
var<storage, read_write> particle_velocities: array<vec3f>;

@group(0) @binding(5)
var<storage, read_write> particle_goals: array<Goal>;

@group(0) @binding(6)
var<storage, read_write> time: f32;

@group(0) @binding(7)
var<storage, read_write> goal_motions: array<GoalMotion>;

@group(0) @binding(8)
var<storage, read_write> status: atomic<u32>;

override FRAMES_PER_SECOND: u32;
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
    if global_index == 0 {
        set_shader_id();
    }
    if global_index >= arrayLength(&particle_velocities) {
        return;
    }

    let flags = particle_flags[global_index];
    if (flags & IS_ACTIVE) == 0 {
        return;
    }

    let velocity = particle_velocities[global_index];
    let pushed = velocity + time_step * vec3f(globals.gravity_x, globals.gravity_y, globals.gravity_z);
    let damping_factor = 1. + time_step * max(globals.damping, 0.);

    var motion: GoalMotion;
    if (flags & HAS_GOAL) != 0 && global_index < arrayLength(&goal_motions) {
        motion = goal_motions[global_index];
    }
    if (flags & HAS_GOAL) == 0 || motion.released != 0 {
        particle_velocities[global_index] = pushed / damping_factor;
        return;
    }

    let goal = particle_goals[global_index];
    // Backward Euler calls for the goal at step end. Sample at step start instead
    // to avoid extrapolating beyond the last known goal when crossing a frame boundary.
    let factor = time * f32(FRAMES_PER_SECOND);
    let to_goal = goal.position - particle_positions_and_collider_bits[global_index].position
        + factor * motion.displacement;
    let goal_stiffness = max(goal.stiffness, 0.);
    let pulled = pushed + to_goal * (time_step * goal_stiffness);
    let spring_factor = damping_factor + time_step * time_step * goal_stiffness;

    particle_velocities[global_index] = pulled / spring_factor;
}
fn is_error() -> bool {
    return (atomicLoad(&status) & 0x0000FFFFu) != 0;
}

fn set_shader_id() {
    atomicAnd(&status, 0x0000FFFFu);
    atomicOr(&status, SHADER_ID << 16);
}
