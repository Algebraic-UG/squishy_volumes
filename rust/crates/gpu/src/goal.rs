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

use nalgebra::Vector3;

use squishy_volumes_xpu::GoalMotion;

use crate::{Allocation, AllocatorError, AllowedInBinding};

#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable, Debug)]
pub struct Goal {
    pub position: Vector3<f32>,
    pub stiffness: f32,
}

impl AllowedInBinding for Goal {}
impl AllowedInBinding for GoalMotion {}

pub(crate) fn allocate_goal_motions(
    device: &wgpu::Device,
    motions: &[GoalMotion],
) -> Result<Allocation, AllocatorError> {
    if motions.is_empty() {
        Allocation::new(device, "goal_motions", &[GoalMotion::default()])
    } else {
        Allocation::new(device, "goal_motions", motions)
    }
}
