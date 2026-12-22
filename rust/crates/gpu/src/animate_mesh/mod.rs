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

use std::num::NonZeroU32;

use nalgebra::Vector4;
use squishy_volumes_mesh_util::{Triangle, compute_triangle_lists};

use super::*;

pub struct AnimateMesh {
    clear_buffer: ClearBuffer,
    move_vertices: CompiledModule,
    compute_triangle_normals: CompiledModule,
    compute_vertex_normals: CompiledModule,

    workgroup_size: NonZeroU32,
    dispatch_limit: NonZeroU32,
}

#[derive(Clone, Copy)]
pub struct Settings {
    pub workgroup_size: NonZeroU32,
    pub dispatch_limit: NonZeroU32,
    pub frames_per_second: u32,
}

pub struct Parameters;

pub struct Input {
    pub time: Allocation,
    pub vertex_positions_start: Allocation,
    pub vertex_positions_end: Allocation,
    pub vertex_triangle_offsets: Allocation,
    pub vertex_triangle_lists: Option<Allocation>,
    pub triangle_indices: Allocation,
}

#[derive(Clone)]
pub struct InputData<'a> {
    pub time: f32,
    pub vertex_positions_start: &'a [Vector4<f32>],
    pub vertex_positions_end: &'a [Vector4<f32>],
    pub triangle_indices: &'a [Triangle],
}

impl Input {
    pub fn new(
        device: &wgpu::Device,
        InputData {
            time,
            vertex_positions_start,
            vertex_positions_end,
            triangle_indices,
        }: InputData,
    ) -> Result<Self, AllocatorError> {
        assert_eq!(vertex_positions_start.len(), vertex_positions_end.len());
        assert!(triangle_indices.iter().all(|indices| {
            indices
                .iter()
                .all(|&index| (index as usize) < vertex_positions_start.len())
        }));

        let vertex_triangle_lists =
            compute_triangle_lists(vertex_positions_start.len(), triangle_indices);

        let vertex_triangle_offsets = prefix_sum_on_cpu(
            &vertex_triangle_lists
                .iter()
                .map(|v| v.len() as u32)
                .collect::<Vec<_>>(),
        );
        let vertex_triangle_lists = vertex_triangle_lists
            .into_iter()
            .flatten()
            .collect::<Vec<_>>();

        let time = Allocation::new(device, "time", &[time])?;
        let vertex_positions_start =
            Allocation::new(device, "vertex_positions_start", vertex_positions_start)?;
        let vertex_positions_end =
            Allocation::new(device, "vertex_positions_end", vertex_positions_end)?;
        let vertex_triangle_offsets =
            Allocation::new(device, "vertex_triangle_offsets", &vertex_triangle_offsets)?;
        let vertex_triangle_lists = (!vertex_triangle_lists.is_empty())
            .then(|| Allocation::new(device, "vertex_triangle_lists", &vertex_triangle_lists))
            .transpose()?;

        let triangle_indices = Allocation::new(device, "triangle_indices", triangle_indices)?;

        Ok(Self {
            time,
            vertex_positions_start,
            vertex_positions_end,
            vertex_triangle_offsets,
            vertex_triangle_lists,
            triangle_indices,
        })
    }
}

pub struct Output {
    pub vertex_positions: Allocation,
    pub vertex_normals: Allocation,
    pub triangle_normals: Allocation,
}

impl PipelinePart for AnimateMesh {
    type Settings = Settings;
    type Parameters = Parameters;
    type Input = Input;
    type Output = Output;

    fn new(
        context: &mut GpuContext,
        Settings {
            workgroup_size,
            dispatch_limit,
            frames_per_second,
        }: Settings,
    ) -> Result<Self, PipelineError> {
        let clear_buffer = ClearBuffer::new(
            context,
            clear_buffer::Settings {
                workgroup_size,
                dispatch_limit,
            },
        )?;

        let_compiled_module!(
            move_vertices,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (f32::MIN_BINDING_SIZE, false),            // time
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_positions_start
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_positions_end
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_positions
                ],
                immediate_size: 0,
                constants: [("FRAMES_PER_SECOND", frames_per_second as f64)],
            }
        );

        let_compiled_module!(
            compute_triangle_normals,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_positions_start
                    (Triangle::MIN_BINDING_SIZE, false),       // triangle_indices
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // triangle_normals
                ],
                immediate_size: 0,
                constants: [],
            }
        );

        let_compiled_module!(
            compute_vertex_normals,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (u32::MIN_BINDING_SIZE, false),            // vertex_triangle_offsets
                    (u32::MIN_BINDING_SIZE, false),            // vertex_triangle_lists
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_positions
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // vertex_normals
                    (Triangle::MIN_BINDING_SIZE, false),       // triangle_indices
                    (Vector4::<f32>::MIN_BINDING_SIZE, false), // triangle_normals
                ],
                immediate_size: 0,
                constants: [],
            }
        );

        Ok(Self {
            clear_buffer,
            move_vertices,
            compute_triangle_normals,
            compute_vertex_normals,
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
            vertex_positions_start,
            vertex_positions_end,
            vertex_triangle_offsets,
            vertex_triangle_lists,
            triangle_indices,
        }: Input,
        _: Parameters,
    ) -> Result<Output, Error> {
        let num_vertices = vertex_positions_start.len::<Vector4<f32>>();
        let num_triangles = triangle_indices.len::<Triangle>();
        let vertex_positions = context
            .allocator()?
            .allocate::<Vector4<f32>>("vertex_positions", num_vertices)?;
        let triangle_normals = context
            .allocator()?
            .allocate::<Vector4<f32>>("triangle_normals", num_triangles)?;
        let vertex_normals = context
            .allocator()?
            .allocate::<Vector4<f32>>("vertex_normals", num_vertices)?;

        {
            let [x, y, z] = Indirect::new(DispatchSettings {
                workgroup_size: self.workgroup_size,
                dispatch_limit: self.dispatch_limit,
                len: num_vertices.get() as u32,
            })
            .direct();
            context
                .enter_module(
                    encoder,
                    &self.move_vertices,
                    [
                        time.binding(),
                        vertex_positions_start.binding(),
                        vertex_positions_end.binding(),
                        vertex_positions.binding(),
                    ],
                )
                .dispatch_workgroups(x, y, z);
        }

        {
            let [x, y, z] = Indirect::new(DispatchSettings {
                workgroup_size: self.workgroup_size,
                dispatch_limit: self.dispatch_limit,
                len: num_triangles.get() as u32,
            })
            .direct();

            context
                .enter_module(
                    encoder,
                    &self.compute_triangle_normals,
                    [
                        vertex_positions.binding(),
                        triangle_indices.binding(),
                        triangle_normals.binding(),
                    ],
                )
                .dispatch_workgroups(x, y, z);
        }

        if let Some(vertex_triangle_lists) = vertex_triangle_lists.as_ref() {
            let [x, y, z] = Indirect::new(DispatchSettings {
                workgroup_size: self.workgroup_size,
                dispatch_limit: self.dispatch_limit,
                len: num_vertices.get() as u32,
            })
            .direct();

            context
                .enter_module(
                    encoder,
                    &self.compute_vertex_normals,
                    [
                        vertex_triangle_offsets.binding(),
                        vertex_triangle_lists.binding(),
                        vertex_positions.binding(),
                        vertex_normals.binding(),
                        triangle_indices.binding(),
                        triangle_normals.binding(),
                    ],
                )
                .dispatch_workgroups(x, y, z);
        } else {
            self.clear_buffer.record(
                context,
                &mut encoder.scope(Some("zero_vertex_normals")),
                clear_buffer::Input {
                    buffer: vertex_normals.clone(),
                },
                clear_buffer::Parameters,
            )?;
        }

        Ok(Output {
            vertex_positions,
            vertex_normals,
            triangle_normals,
        })
    }
}
