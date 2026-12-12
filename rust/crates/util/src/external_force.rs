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

#[cfg(test)]
mod test;

use nalgebra::Vector3;

use crate::{AnimatedGlobals, T};

/// The velocity after gravity, global damping and the goal spring acted for `time_step`.
///
/// `goal` is the offset to the particle's goal and its stiffness, if it has one. Damping and the
/// goal spring are integrated implicitly (backward Euler, with the spring evaluated where the
/// particle will be after the step), so they never add energy, however stiff or damped
/// they are. The spring can still overshoot the goal and oscillate around it.
/// Negative stiffness or damping is treated as zero.
#[inline]
pub fn apply_external_force(
    velocity: &Vector3<T>,
    goal: Option<(&Vector3<T>, f32)>,
    globals: &AnimatedGlobals,
    time_step: T,
) -> Vector3<T> {
    let gravity = Vector3::new(globals.gravity_x, globals.gravity_y, globals.gravity_z).cast::<T>();
    let pushed = velocity + gravity * time_step;
    let damping_factor = 1. + time_step * (globals.damping as T).max(0.);

    let Some((to_goal, goal_stiffness)) = goal else {
        return pushed / damping_factor;
    };

    let goal_stiffness = (goal_stiffness as T).max(0.);
    let pulled = pushed + to_goal * (time_step * goal_stiffness);
    let spring_factor = damping_factor + time_step * time_step * goal_stiffness;

    pulled / spring_factor
}
