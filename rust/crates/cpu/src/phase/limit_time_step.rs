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

use rayon::iter::{IndexedParallelIterator, IntoParallelRefIterator, ParallelIterator};
use squishy_volumes_util::{
    ParticleFlags, limit_time_step_by_isolated_particles, limit_time_step_by_speed_of_sound,
    limit_time_step_by_volume_change, principal_stretches, profile,
};

use super::*;

impl CpuState {
    pub fn limit_time_step(&mut self) {
        profile!("limit_time_step");

        if !self.adaptive_time_step_state.adaptive_time_steps {
            self.adaptive_time_step_state.push_current_limit();
            return;
        }

        let grid_node_size = self.frame_input.header().consts.scaled_grid_node_size();

        (
            self.adaptive_time_step_state.time_step_by_sound,
            self.adaptive_time_step_state.time_step_by_isolated,
        ) = self.limit_time_step_by_sound_and_isolated_particles(grid_node_size);
        self.adaptive_time_step_state.time_step_by_velocity =
            self.limit_time_step_by_velocity(grid_node_size);
        self.adaptive_time_step_state.time_step_by_deformation =
            self.limit_time_step_by_deformation();

        self.adaptive_time_step_state.push_current_limit();
    }

    fn limit_time_step_by_sound_and_isolated_particles(
        &self,
        grid_node_size: f32,
    ) -> (Option<f32>, Option<f32>) {
        profile!("limit_time_step_by_sound_and_isolated_particles");
        self.particles
            .parameters
            .par_iter()
            .zip(&self.particles.position_gradients)
            .zip(&self.particles.flags)
            .filter(|(_, flags)| flags.contains(ParticleFlags::IS_ACTIVE))
            .map(|((parameters, position_gradient), flags)| {
                let principal_stretches = principal_stretches(position_gradient);
                (
                    Some(limit_time_step_by_speed_of_sound(
                        flags,
                        parameters,
                        &principal_stretches,
                        grid_node_size,
                    )),
                    Some(limit_time_step_by_isolated_particles(
                        flags,
                        parameters,
                        &principal_stretches,
                        grid_node_size,
                    )),
                )
            })
            .reduce(
                || (None, None),
                |(sound, isolated), (other_sound, other_isolated)| {
                    (
                        smaller_limit(sound, other_sound),
                        smaller_limit(isolated, other_isolated),
                    )
                },
            )
    }

    fn limit_time_step_by_velocity(&self, grid_node_size: f32) -> Option<f32> {
        self.particles
            .velocities
            .par_iter()
            .zip(&self.particles.flags)
            .filter_map(|(e, flags)| flags.contains(ParticleFlags::IS_ACTIVE).then_some(e))
            .map(|velocity| {
                squishy_volumes_util::limit_time_step_by_velocity(velocity, grid_node_size)
            })
            .min_by(f32::total_cmp)
    }

    pub fn limit_time_step_by_collider(&self) -> Option<f32> {
        squishy_volumes_util::limit_time_step_by_collider_velocities(
            self.frame_input.vertex_velocities().iter().copied(),
            self.frame_input.header().consts.scaled_grid_node_size(),
        )
    }

    fn limit_time_step_by_deformation(&self) -> Option<f32> {
        self.particles
            .velocity_gradients
            .par_iter()
            .zip(&self.particles.parameters)
            .zip(&self.particles.flags)
            .filter(|(_, flags)| flags.contains(ParticleFlags::IS_ACTIVE))
            .map(|((velocity_gradient, parameters), flags)| {
                squishy_volumes_util::limit_time_step_by_deformation(velocity_gradient).min(
                    limit_time_step_by_volume_change(flags, parameters, velocity_gradient),
                )
            })
            .min_by(f32::total_cmp)
    }
}

fn smaller_limit(a: Option<f32>, b: Option<f32>) -> Option<f32> {
    match (a, b) {
        (Some(a), Some(b)) => Some(std::cmp::min_by(a, b, f32::total_cmp)),
        (a, None) => a,
        (None, b) => b,
    }
}
