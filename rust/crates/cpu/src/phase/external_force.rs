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

use rayon::iter::{IntoParallelIterator, ParallelIterator};
use squishy_volumes_util::{ParticleFlags, apply_external_force, profile};

use super::*;

impl CpuState {
    pub fn external_force(&mut self) -> Result<(), Error> {
        profile!("external_force");
        let time_step = self.adaptive_time_step_state.allowed_time_step();
        let globals = &self.animated_globals;

        // Backward Euler calls for the goal at step end. Sample at step start instead
        // to avoid extrapolating beyond the last known goal when crossing a frame boundary.
        let factor = self.frame_input.frame_factor();
        let particles = &mut self.particles;
        (
            &particles.positions,
            &mut particles.velocities,
            &particles.goal_positions,
            &particles.goal_stiffnesses,
            &particles.flags,
            &particles.sort_map,
        )
            .into_par_iter()
            .filter(|(_, _, _, _, flags, _)| flags.contains(ParticleFlags::IS_ACTIVE))
            .for_each(|(position, velocity, start, stiffness, flags, &original)| {
                let to_goal = flags
                    .contains(ParticleFlags::HAS_GOAL)
                    .then(|| {
                        self.goal_motions
                            .get(original as usize)
                            .copied()
                            .unwrap_or_default()
                    })
                    .filter(|motion| motion.released == 0)
                    .map(|motion| start - position + motion.displacement * factor);
                let goal = to_goal.as_ref().map(|offset| (offset, *stiffness));
                *velocity = apply_external_force(velocity, goal, globals, time_step);
            });

        Ok(())
    }
}
