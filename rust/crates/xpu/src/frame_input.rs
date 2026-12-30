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
use squishy_volumes_file_input::{
    BulkAttribute, FrameBulkCollider, FrameBulkParticles, FrameVerificationError, Header,
    InputConsts, InputFrame, InputReader, ObjectCollider, OwnedFrameBulk,
};
use squishy_volumes_mesh_util::{Topology, TopologyInput};
use squishy_volumes_util::ParticleFlags;

use crate::{Collider, SolverError};

#[derive(thiserror::Error, Debug)]
pub enum FrameInputError {
    #[error("the time {time} is before the start of frame {frame}")]
    TimeBeforeFrame { time: f64, frame: usize },

    #[error("failed to read the input file")]
    Input(#[from] squishy_volumes_file_input::Error),

    #[error("something is wrong with the mesh inputs")]
    Mesh(#[from] squishy_volumes_mesh_util::Error),
}

const TOLERATED_FRAMES_BEFORE_FRAME_START: f64 = 1e-4;

#[repr(C)]
#[derive(Clone, Copy, Default, bytemuck::Pod, bytemuck::Zeroable)]
pub struct GoalMotion {
    pub displacement: Vector3<f32>,
    pub released: u32,
}

pub struct FrameInput {
    frame: usize,
    seconds_into_frame: f64,
    input_reader: InputReader,

    topology: Topology,

    // needs to be rebuilt every frame change
    bvh: squishy_volumes_mesh_util::BoundingVolumeHierarchy,

    collider_start: Collider,
    collider_end: Collider,

    // from a to b (or zero)
    vertex_velocities: Vec<nalgebra::Vector3<f32>>,

    next_input_frame: Option<InputFrame>,
}

impl FrameInput {
    pub fn new(
        mut input_reader: InputReader,
        io_collider: squishy_volumes_file_frame::Collider,
        frame: usize,
        time: f64,
    ) -> Result<Self, FrameInputError> {
        let seconds_into_frame =
            seconds_into_frame(time, frame, input_reader.header().consts.frames_per_second)?;

        let inv_scale = 1. / input_reader.header().consts.simulation_scale;

        let topology = create_topology(&mut input_reader)?;

        let collider_start: Collider = io_collider.into();

        let next_input_frame = (frame + 1 < input_reader.len())
            .then(|| input_reader.read_frame(frame + 1))
            .transpose()?;

        let mut collider_end = collider_start.clone();
        let vertex_velocities;
        if let Some(next_input_frame) = next_input_frame.as_ref() {
            update_collider(
                inv_scale,
                input_reader.header(),
                &mut collider_end,
                &next_input_frame.bulk,
            )
            .map_err(|error| error.attach_frame(frame + 1))?;
            vertex_velocities = linear_vertex_velocities(
                &input_reader.header().consts,
                &collider_start,
                &collider_end,
            );
        } else {
            vertex_velocities =
                vec![nalgebra::Vector3::zeros(); collider_start.vertex_positions.len()];
        };

        let bvh = update_bvh(
            &input_reader.header().consts,
            &topology,
            &collider_start,
            &collider_end,
        );

        Ok(Self {
            frame,
            seconds_into_frame,
            input_reader,
            topology,
            bvh,
            collider_start,
            collider_end,
            vertex_velocities,
            next_input_frame,
        })
    }

    pub fn frame(&self) -> usize {
        self.frame
    }

    pub fn goal_motions(
        &self,
        start: impl Fn(usize) -> Vector3<f32>,
    ) -> Result<Vec<GoalMotion>, SolverError> {
        let Some(next) = &self.next_input_frame else {
            return Ok(Vec::new());
        };
        goal_motions(self.header(), &next.bulk, start).map_err(|error| self.next_frame_error(error))
    }

    pub fn next_input_frame(&mut self) -> Option<InputFrame> {
        self.next_input_frame.take()
    }

    pub fn time(&self) -> f64 {
        frame_start(self.frame, self.header().consts.frames_per_second) + self.seconds_into_frame
    }

    pub fn seconds_into_frame(&self) -> f64 {
        self.seconds_into_frame
    }

    pub fn set_seconds_into_frame(&mut self, seconds_into_frame: f64) {
        self.seconds_into_frame = seconds_into_frame.max(0.);
    }

    pub fn advance(&mut self, seconds: f64) {
        self.seconds_into_frame += seconds;
    }

    pub fn is_frame_finished(&self) -> bool {
        self.seconds_into_frame >= self.header().consts.seconds_per_frame()
    }

    pub fn frame_factor(&self) -> f32 {
        (self.seconds_into_frame * self.header().consts.frames_per_second as f64) as f32
    }

    pub fn load_next(&mut self) -> Result<(), FrameInputError> {
        self.frame += 1;
        self.set_seconds_into_frame(
            self.seconds_into_frame - self.header().consts.seconds_per_frame(),
        );

        if self.frame >= self.input_reader.len() {
            return Ok(());
        }

        self.collider_start = self.collider_end.clone();

        self.next_input_frame = (self.frame + 1 < self.input_reader.len())
            .then(|| self.input_reader.read_frame(self.frame + 1))
            .transpose()?;

        let inv_scale = 1. / self.input_reader.header().consts.simulation_scale;
        if let Some(next_input_frame) = self.next_input_frame.as_ref() {
            update_collider(
                inv_scale,
                self.input_reader.header(),
                &mut self.collider_end,
                &next_input_frame.bulk,
            )
            .map_err(|error| error.attach_frame(self.frame + 1))?;
            self.vertex_velocities = linear_vertex_velocities(
                &self.input_reader.header().consts,
                &self.collider_start,
                &self.collider_end,
            );
        } else {
            self.vertex_velocities =
                vec![nalgebra::Vector3::zeros(); self.collider_start.vertex_positions.len()];
        };

        self.bvh = update_bvh(
            &self.header().consts,
            &self.topology,
            &self.collider_start,
            &self.collider_end,
        );

        Ok(())
    }

    pub fn next_frame_error(&self, error: FrameVerificationError) -> SolverError {
        SolverError::ApplyNextInput(error.attach_frame(self.frame + 1))
    }

    pub fn header(&self) -> &Header {
        self.input_reader.header()
    }

    pub fn collider_start(&self) -> &Collider {
        &self.collider_start
    }

    pub fn collider_end(&self) -> &Collider {
        &self.collider_end
    }

    pub fn topology(&self) -> &squishy_volumes_mesh_util::Topology {
        &self.topology
    }

    pub fn bvh(&self) -> &squishy_volumes_mesh_util::BoundingVolumeHierarchy {
        &self.bvh
    }

    pub fn vertex_velocities(&self) -> &[nalgebra::Vector3<f32>] {
        &self.vertex_velocities
    }
}

fn frame_start(frame: usize, frames_per_second: u32) -> f64 {
    frame as f64 / frames_per_second as f64
}

fn seconds_into_frame(
    time: f64,
    frame: usize,
    frames_per_second: u32,
) -> Result<f64, FrameInputError> {
    let seconds_into_frame = time - frame_start(frame, frames_per_second);
    let tolerated_seconds = TOLERATED_FRAMES_BEFORE_FRAME_START / frames_per_second as f64;
    if seconds_into_frame < -tolerated_seconds {
        return Err(FrameInputError::TimeBeforeFrame { time, frame });
    }
    Ok(seconds_into_frame.max(0.))
}

fn linear_vertex_velocities(
    consts: &InputConsts,
    collider_start: &Collider,
    collider_end: &Collider,
) -> Vec<nalgebra::Vector3<f32>> {
    collider_start
        .vertex_positions
        .iter()
        .zip(&collider_end.vertex_positions)
        .map(|(start, end)| (end - start) * consts.frames_per_second as f32)
        .collect()
}

fn update_bvh(
    consts: &InputConsts,
    topology: &squishy_volumes_mesh_util::Topology,
    collider_start: &Collider,
    collider_end: &Collider,
) -> squishy_volumes_mesh_util::BoundingVolumeHierarchy {
    use squishy_volumes_util::Aabb;

    let margin = consts.forget_distance();
    let aabbs = topology
        .triangle_indices()
        .iter()
        .map(|triangle| {
            let aabb = Aabb::new_from_ref(triangle.iter().flat_map(|vertex_index| {
                [
                    &collider_start.vertex_positions[*vertex_index as usize],
                    &collider_end.vertex_positions[*vertex_index as usize],
                ]
            }));

            Aabb {
                min: aabb
                    .min
                    .map(|c| ((c - margin) / consts.scaled_leaf_size()).floor() as i32),
                max: aabb
                    .max
                    .map(|c| ((c + margin) / consts.scaled_leaf_size()).ceil() as i32),
            }
        })
        .collect();

    squishy_volumes_mesh_util::BoundingVolumeHierarchy::new(aabbs, consts.leaf_threshold)
}

fn create_topology(input_reader: &mut InputReader) -> Result<Topology, FrameInputError> {
    let bulk = input_reader.read_frame(0)?.bulk;
    let mut topology_inputs = Vec::new();
    (|| -> Result<(), squishy_volumes_file_input::FrameVerificationError> {
        for bulk in &bulk {
            if bulk.meta.captured_attribute != BulkAttribute::Collider(FrameBulkCollider::Triangles)
            {
                continue;
            }
            let ObjectCollider {
                collider_id,
                vertex_range,
                ..
            } = input_reader
                .header()
                .get_collider_object(&bulk.meta.object_name)?;

            topology_inputs.push(TopologyInput {
                name: &bulk.meta.object_name,
                collider_id: *collider_id,
                num_vertices: vertex_range.len() as u32,
                triangle_indices: bulk.assume_ints()?,
            });
        }
        Ok(())
    })()
    .map_err(|error| error.attach_frame(0))?;
    Ok(Topology::new(topology_inputs.into_iter())?)
}

fn goal_motions(
    header: &Header,
    bulk: &[OwnedFrameBulk],
    start: impl Fn(usize) -> Vector3<f32>,
) -> Result<Vec<GoalMotion>, FrameVerificationError> {
    let mut motions = None;
    let stationary = || vec![GoalMotion::default(); header.total_particles];
    let inv_scale = 1. / header.consts.simulation_scale;
    for bulk in bulk {
        let BulkAttribute::Particles(attribute) = bulk.meta.captured_attribute else {
            continue;
        };
        let range = || {
            header
                .get_particle_object(&bulk.meta.object_name)
                .map(|object| object.particle_range.clone())
        };
        match attribute {
            FrameBulkParticles::GoalPosition => {
                let positions = bulk.assume_floats::<Vector3<f32>>()?;
                let motions = motions.get_or_insert_with(stationary);
                for (i, end) in range()?.zip(positions) {
                    motions[i].displacement = end * inv_scale - start(i);
                }
            }
            FrameBulkParticles::Flags => {
                let flags = bulk.assume_ints::<[ParticleFlags; 2]>()?;
                for (i, &[mask, values]) in range()?.zip(flags) {
                    if mask.contains(ParticleFlags::HAS_GOAL) {
                        let motions = motions.get_or_insert_with(stationary);
                        motions[i].released = u32::from(!values.contains(ParticleFlags::HAS_GOAL));
                    }
                }
            }
            _ => {}
        }
    }
    Ok(motions.unwrap_or_default())
}

fn update_collider(
    inv_scale: f32,
    header: &Header,
    collider: &mut Collider,
    bulk: &[OwnedFrameBulk],
) -> Result<(), squishy_volumes_file_input::FrameVerificationError> {
    for bulk in bulk {
        if let BulkAttribute::Collider(ref attr) = bulk.meta.captured_attribute {
            let ObjectCollider {
                vertex_range,
                triangle_range,
                ..
            } = header.get_collider_object(&bulk.meta.object_name)?;

            match attr {
                FrameBulkCollider::Position => {
                    collider.vertex_positions[vertex_range.clone()]
                        .copy_from_slice(bulk.assume_floats()?);
                    collider.vertex_positions[vertex_range.clone()]
                        .iter_mut()
                        .for_each(|p| {
                            p[0] *= inv_scale;
                            p[1] *= inv_scale;
                            p[2] *= inv_scale;
                        });
                }
                FrameBulkCollider::Friction => {
                    collider.triangle_frictions[triangle_range.clone()]
                        .copy_from_slice(bulk.assume_floats()?);
                }
                FrameBulkCollider::Triangles => {
                    unreachable!("verification rejects triangles after the first frame")
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{FrameInputError, frame_start, seconds_into_frame};

    const FRAMES_PER_SECOND: u32 = 24;

    #[test]
    fn overshoot_is_kept() {
        let overshoot = 0.001;
        let time = frame_start(22, FRAMES_PER_SECOND) + overshoot;
        let seconds = seconds_into_frame(time, 22, FRAMES_PER_SECOND).unwrap();
        assert!((seconds - overshoot).abs() < 1e-12);
    }

    #[test]
    fn rounding_to_just_before_the_frame_is_zero_seconds_into_it() {
        let time = frame_start(22, FRAMES_PER_SECOND).next_down();
        assert_eq!(seconds_into_frame(time, 22, FRAMES_PER_SECOND).unwrap(), 0.);

        let seconds_lost_to_f32 = 1e-7 / FRAMES_PER_SECOND as f64;
        let time = frame_start(22, FRAMES_PER_SECOND) - seconds_lost_to_f32;
        assert_eq!(seconds_into_frame(time, 22, FRAMES_PER_SECOND).unwrap(), 0.);
    }

    #[test]
    fn time_of_the_previous_frame_is_rejected() {
        let time = frame_start(21, FRAMES_PER_SECOND);
        assert!(matches!(
            seconds_into_frame(time, 22, FRAMES_PER_SECOND),
            Err(FrameInputError::TimeBeforeFrame { frame: 22, .. })
        ));
    }
}
