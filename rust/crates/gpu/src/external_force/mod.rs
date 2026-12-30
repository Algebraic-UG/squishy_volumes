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

use nalgebra::Vector4;
use squishy_volumes_util::{AnimatedGlobals, ParticleFlags};
use squishy_volumes_xpu::GoalMotion;
use std::num::NonZeroU32;

use super::*;

pub struct ExternalForce {
    external_force: CompiledModule,

    workgroup_size: NonZeroU32,
    dispatch_limit: NonZeroU32,
}

#[derive(Clone, Copy)]
pub struct Settings {
    pub frames_per_second: u32,
    pub workgroup_size: NonZeroU32,
    pub dispatch_limit: NonZeroU32,
}

pub struct Parameters;

pub struct Input {
    pub time: Allocation,
    pub goal_motions: Allocation,
    pub time_step: Allocation,
    pub globals: Allocation,
    pub particle_flags: Allocation,
    pub particle_positions_and_collider_bits: Allocation,
    pub particle_velocities: Allocation,
    pub particle_goals: Allocation,
}

pub struct InputData<'a> {
    pub time_step: f32,
    pub globals: AnimatedGlobals,
    pub particle_flags: &'a [ParticleFlags],
    pub particle_positions_and_collider_bits: &'a [PositionAndColliderBits],
    pub particle_velocities: &'a [Vector4<f32>],
    pub particle_goals: &'a [Goal],
}

impl Input {
    pub fn new(
        device: &wgpu::Device,
        InputData {
            time_step,
            globals,
            particle_flags,
            particle_positions_and_collider_bits,
            particle_velocities,
            particle_goals,
        }: InputData,
    ) -> Result<Self, Error> {
        let time_step = Allocation::new(device, "time_step", &[time_step])?;
        let globals = Allocation::new(device, "globals", &[globals])?;
        let particle_flags = Allocation::new(device, "particle_flags", particle_flags)?;
        let particle_positions_and_collider_bits = Allocation::new(
            device,
            "particle_positions_and_collider_bits",
            particle_positions_and_collider_bits,
        )?;
        let particle_velocities =
            Allocation::new(device, "particle_velocities", particle_velocities)?;
        let particle_goals = Allocation::new(device, "particle_goals", particle_goals)?;

        Ok(Self {
            time: Allocation::new(device, "time", &[0_f32])?,
            goal_motions: allocate_goal_motions(device, &[])?,
            time_step,
            globals,
            particle_flags,
            particle_positions_and_collider_bits,
            particle_velocities,
            particle_goals,
        })
    }
}

pub struct Output;

impl PipelinePart for ExternalForce {
    type Settings = Settings;
    type Parameters = Parameters;
    type Input = Input;
    type Output = Output;

    fn new(
        context: &mut GpuContext,
        Settings {
            frames_per_second,
            workgroup_size,
            dispatch_limit,
        }: Settings,
    ) -> Result<Self, PipelineError> {
        let_compiled_module!(
            external_force,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (f32::MIN_BINDING_SIZE, false),                     // time_step
                    (AnimatedGlobals::MIN_BINDING_SIZE, false),         // globals_start
                    (ParticleFlags::MIN_BINDING_SIZE, false),           // particle_flags
                    (PositionAndColliderBits::MIN_BINDING_SIZE, false), // particle_positions_and_collider_bits
                    (Vector4::<f32>::MIN_BINDING_SIZE, false),          // particle_velocities
                    (Goal::MIN_BINDING_SIZE, false),                    // particle_goals
                    (f32::MIN_BINDING_SIZE, false),
                    (GoalMotion::MIN_BINDING_SIZE, false),
                ],
                immediate_size: 0,
                constants: [("FRAMES_PER_SECOND", frames_per_second as f64)]
            }
        );

        Ok(Self {
            external_force,
            workgroup_size,
            dispatch_limit,
        })
    }

    fn record(
        &self,
        context: &mut GpuContext,
        encoder: &mut CommandEncoder,
        Input {
            time,
            goal_motions,
            time_step,
            globals,
            particle_flags,
            particle_positions_and_collider_bits,
            particle_velocities,
            particle_goals,
        }: Input,
        _: Parameters,
    ) -> Result<Output, Error> {
        let [x, y, z] = Indirect::new(DispatchSettings {
            workgroup_size: self.workgroup_size,
            dispatch_limit: self.dispatch_limit,
            len: particle_velocities.len::<Vector4<f32>>().get() as u32,
        })
        .direct();

        context
            .enter_module(
                encoder,
                &self.external_force,
                [
                    time_step.binding(),
                    globals.binding(),
                    particle_flags.binding(),
                    particle_positions_and_collider_bits.binding(),
                    particle_velocities.binding(),
                    particle_goals.binding(),
                    time.binding(),
                    goal_motions.binding(),
                ],
            )
            .dispatch_workgroups(x, y, z);

        Ok(Output)
    }
}
