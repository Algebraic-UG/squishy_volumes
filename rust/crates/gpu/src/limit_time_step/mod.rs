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

use std::num::NonZeroU32;

#[cfg(test)]
mod test;

use nalgebra::{Matrix4x3, Vector4};
use squishy_volumes_util::{ParticleFlags, ParticleParameters, TIME_STEP_GROWTH_FACTOR};

use crate::time_step_limits::TimeStepLimits;

use super::*;

pub struct LimitTimeStep {
    limit_time_step_per_particle: LimitTimeStepPerParticle,
    find_minimum_time_step_limits: FindMinimumTimeStepLimits,
    combine_time_step_limits: CompiledModule,
}

#[derive(Clone)]
pub struct Settings {
    pub workgroup_size: NonZeroU32,
    pub dispatch_limit: NonZeroU32,
    pub grid_node_size: f32,
    pub max_time_step: f32,
}

pub struct Parameters {
    pub time_step_by_collider: f32,
}

pub struct Input {
    pub indirect_particles: Allocation,
    pub particle_flags: Allocation,
    pub particle_parameters: Allocation,
    pub particle_position_gradients: Allocation,
    pub particle_velocities: Allocation,
    pub particle_velocity_gradients: Allocation,
    pub time_step: Allocation,
}

#[derive(Clone)]
pub struct InputData<'a> {
    pub particle_flags: &'a [ParticleFlags],
    pub particle_parameters: &'a [ParticleParameters],
    pub particle_position_gradients: &'a [Matrix4x3<f32>],
    pub particle_velocities: &'a [Vector4<f32>],
    pub particle_velocity_gradients: &'a [Matrix4x3<f32>],
    pub previous_time_step: Option<f32>,
}

impl Input {
    pub fn new(
        device: &wgpu::Device,
        Settings {
            workgroup_size,
            dispatch_limit,
            ..
        }: Settings,
        InputData {
            particle_flags,
            particle_parameters,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
            previous_time_step,
        }: InputData,
    ) -> Result<Self, Error> {
        check_length!(particle_flags, particle_parameters)?;
        check_length!(particle_flags, particle_position_gradients)?;
        check_length!(particle_flags, particle_velocities)?;
        check_length!(particle_flags, particle_velocity_gradients)?;

        let indirect_particles = Indirect::new(DispatchSettings {
            workgroup_size,
            dispatch_limit,
            len: particle_flags.len() as u32,
        });

        let indirect_particles =
            Allocation::new(device, "indirect_particles", &[indirect_particles])?;
        let particle_flags = Allocation::new(device, "particle_parameters", particle_flags)?;
        let particle_parameters =
            Allocation::new(device, "particle_parameters", particle_parameters)?;
        let particle_position_gradients = Allocation::new(
            device,
            "particle_position_gradients",
            particle_position_gradients,
        )?;
        let particle_velocities =
            Allocation::new(device, "particle_velocities", particle_velocities)?;
        let particle_velocity_gradients = Allocation::new(
            device,
            "particle_velocity_gradients",
            particle_velocity_gradients,
        )?;
        let time_step = previous_time_step_allocation(device, previous_time_step)?;

        Ok(Self {
            indirect_particles,
            particle_flags,
            particle_parameters,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
            time_step,
        })
    }
}

pub fn previous_time_step_allocation(
    device: &wgpu::Device,
    previous_time_step: Option<f32>,
) -> Result<Allocation, AllocatorError> {
    Allocation::new(
        device,
        "time_step",
        &[previous_time_step.unwrap_or(f32::MAX)],
    )
}

pub struct Output {
    pub time_step: Allocation,
}

impl PipelinePart for LimitTimeStep {
    type Settings = Settings;
    type Parameters = Parameters;
    type Input = Input;
    type Output = Output;

    fn new(
        context: &mut GpuContext,
        Settings {
            workgroup_size,
            dispatch_limit,
            grid_node_size,
            max_time_step,
        }: Settings,
    ) -> Result<Self, PipelineError> {
        let limit_time_step_per_particle = LimitTimeStepPerParticle::new(
            context,
            limit_time_step_per_particle::Settings {
                workgroup_size,
                dispatch_limit,
                grid_node_size,
            },
        )?;

        let find_minimum_time_step_limits = FindMinimumTimeStepLimits::new(
            context,
            find_minimum_time_step_limits::Settings {
                workgroup_size,
                dispatch_limit,
            },
        )?;

        let_compiled_module!(
            combine_time_step_limits,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (TimeStepLimits::MIN_BINDING_SIZE, false),
                    (f32::MIN_BINDING_SIZE, false),
                ],
                immediate_size: 4,
                constants: [
                    ("MAX_TIME_STEP", max_time_step as f64),
                    ("TIME_STEP_GROWTH_FACTOR", TIME_STEP_GROWTH_FACTOR as f64)
                ]
            }
        );

        Ok(Self {
            limit_time_step_per_particle,
            find_minimum_time_step_limits,
            combine_time_step_limits,
        })
    }

    fn record(
        &self,
        context: &mut GpuContext,
        encoder: &mut CommandEncoder,
        Input {
            indirect_particles,
            particle_flags,
            particle_parameters,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
            time_step,
        }: Input,
        Parameters {
            time_step_by_collider,
        }: Parameters,
    ) -> Result<Output, Error> {
        let limit_time_step_per_particle::Output { time_step_limits } =
            self.limit_time_step_per_particle.record(
                context,
                encoder,
                limit_time_step_per_particle::Input {
                    particle_flags,
                    particle_parameters,
                    particle_position_gradients,
                    particle_velocities,
                    particle_velocity_gradients,
                },
                limit_time_step_per_particle::Parameters,
            )?;

        let find_minimum_time_step_limits::Output {
            minimum_time_step_limits,
        } = self.find_minimum_time_step_limits.record(
            context,
            encoder,
            find_minimum_time_step_limits::Input {
                indirect: indirect_particles,
                time_step_limits,
            },
            find_minimum_time_step_limits::Parameters,
        )?;

        let mut compute_pass = context.enter_module(
            encoder,
            &self.combine_time_step_limits,
            [minimum_time_step_limits.binding(), time_step.binding()],
        );
        compute_pass.set_immediates(0, bytemuck::bytes_of(&time_step_by_collider));
        compute_pass.dispatch_workgroups(1, 1, 1);
        drop(compute_pass);

        Ok(Output { time_step })
    }
}
