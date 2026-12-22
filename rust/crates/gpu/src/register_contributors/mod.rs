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

use std::{num::NonZeroU32, sync::atomic::AtomicU32};

#[cfg(test)]
mod test;

use squishy_volumes_util::ParticleFlags;

use super::*;

/// Registers particles with the grid nodes they contribute to via hash table lookups, inspired by
/// [Farrell 2020, "A Simple GPU Hash Table"](https://nosferalatu.com/SimpleGPUHashTable.html).
pub struct RegisterContributors {
    clear_buffer: ClearBuffer,
    count_contributors: CompiledModule,
    prefix_sum: PrefixSum,
    register_contributors: CompiledModule,

    workgroup_size: NonZeroU32,
    dispatch_limit: NonZeroU32,
}

#[derive(Clone)]
pub struct Settings {
    pub workgroup_size: NonZeroU32,
    pub dispatch_limit: NonZeroU32,
    pub grid_node_size: f32,
    pub table_tries: u32,
}

pub struct Parameters;

pub struct Input {
    pub indirect_nodes: Allocation,
    pub particle_flags: Allocation,
    pub particle_positions_and_collider_bits: Allocation,
    pub hash_table: Allocation,
    pub node_ids_and_collider_bits: Allocation,
}

pub struct Output {
    pub contributor_offsets: Allocation,
    pub contributors: Allocation,
    pub total_contributors: Allocation,
}

impl Input {
    pub fn new(
        device: &wgpu::Device,
        Settings {
            workgroup_size,
            dispatch_limit,
            ..
        }: Settings,
        node_ids_and_collider_bits: &[NodeIdAndColliderBits],
        particle_flags: &[ParticleFlags],
        particle_positions_and_collider_bits: &[PositionAndColliderBits],
    ) -> Result<Self, Error> {
        check_length!(particle_flags, particle_positions_and_collider_bits)?;

        let hash_table = build_hash_table_on_cpu(node_ids_and_collider_bits);

        let indirect_nodes = Indirect::new(DispatchSettings {
            workgroup_size,
            dispatch_limit,
            len: node_ids_and_collider_bits.len() as u32,
        });

        let indirect_nodes = Allocation::new(device, "indirect_nodes", &[indirect_nodes])?;
        let particle_flags = Allocation::new(device, "particle_flags", particle_flags)?;
        let particle_positions_and_collider_bits = Allocation::new(
            device,
            "particle_positions_and_collider_bits",
            particle_positions_and_collider_bits,
        )?;
        let hash_table = Allocation::new(device, "hash_table", &hash_table)?;
        let node_ids_and_collider_bits = Allocation::new(
            device,
            "node_ids_and_collider_bits",
            node_ids_and_collider_bits,
        )?;

        Ok(Self {
            indirect_nodes,
            particle_flags,
            particle_positions_and_collider_bits,
            hash_table,
            node_ids_and_collider_bits,
        })
    }
}

impl PipelinePart for RegisterContributors {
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
            table_tries,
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
            count_contributors,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (ParticleFlags::MIN_BINDING_SIZE, false),
                    (PositionAndColliderBits::MIN_BINDING_SIZE, false),
                    (u32::MIN_BINDING_SIZE, false),
                    (NodeIdAndColliderBits::MIN_BINDING_SIZE, false),
                    (AtomicU32::MIN_BINDING_SIZE, false),
                ],
                immediate_size: 0,
                constants: [
                    ("GRID_NODE_SIZE", grid_node_size as f64),
                    ("TABLE_TRIES", table_tries as f64),
                ]
            }
        );

        let prefix_sum = PrefixSum::new(
            context,
            prefix_sum::Settings {
                workgroup_size,
                dispatch_limit,
            },
        )?;

        let_compiled_module!(
            register_contributors,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [
                    (ParticleFlags::MIN_BINDING_SIZE, false),
                    (PositionAndColliderBits::MIN_BINDING_SIZE, false),
                    (u32::MIN_BINDING_SIZE, false),
                    (NodeIdAndColliderBits::MIN_BINDING_SIZE, false),
                    (AtomicU32::MIN_BINDING_SIZE, false),
                    (u32::MIN_BINDING_SIZE, false),
                    (u32::MIN_BINDING_SIZE, false),
                ],
                immediate_size: 0,
                constants: [
                    ("GRID_NODE_SIZE", grid_node_size as f64),
                    ("TABLE_TRIES", table_tries as f64),
                ]
            }
        );

        Ok(Self {
            clear_buffer,
            count_contributors,
            prefix_sum,
            register_contributors,
            workgroup_size,
            dispatch_limit,
        })
    }

    fn record(
        &self,
        context: &mut GpuContext,
        encoder: &mut CommandEncoder,
        Input {
            indirect_nodes,
            particle_flags,
            particle_positions_and_collider_bits,
            hash_table,
            node_ids_and_collider_bits,
        }: Input,
        _: Parameters,
    ) -> Result<Output, Error> {
        let num_particles = particle_positions_and_collider_bits.len::<PositionAndColliderBits>();
        let num_grid_nodes = node_ids_and_collider_bits.len::<NodeIdAndColliderBits>();
        let [x, y, z] = Indirect::new(DispatchSettings {
            workgroup_size: self.workgroup_size,
            dispatch_limit: self.dispatch_limit,
            len: num_particles.get() as u32,
        })
        .direct();

        let contributor_counts = context
            .allocator()?
            .allocate::<AtomicU32>("contributor_counts", num_grid_nodes)?;

        self.clear_buffer.record(
            context,
            &mut encoder.scope(Some("clear_contributor_counts")),
            clear_buffer::Input {
                buffer: contributor_counts.clone(),
            },
            clear_buffer::Parameters,
        )?;

        context
            .enter_module(
                encoder,
                &self.count_contributors,
                [
                    particle_flags.binding(),
                    particle_positions_and_collider_bits.binding(),
                    hash_table.binding(),
                    node_ids_and_collider_bits.binding(),
                    contributor_counts.binding(),
                ],
            )
            .dispatch_workgroups(x, y, z);

        let prefix_sum::Output {
            prefix_sums: contributor_offsets,
            total_sum,
        } = self.prefix_sum.record(
            context,
            encoder,
            prefix_sum::Input {
                indirect: indirect_nodes,
                numbers: contributor_counts.clone(),
            },
            prefix_sum::Parameters { total_sum: true },
        )?;
        let total_contributors = total_sum.expect("didn't get total sum");

        let contributors = context.allocator()?.allocate::<u32>(
            "contributors",
            (num_particles.get() * 27).try_into().unwrap(),
        )?;

        self.clear_buffer.record(
            context,
            &mut encoder.scope(Some("clear_contributor_counts_again")),
            clear_buffer::Input {
                buffer: contributor_counts.clone(),
            },
            clear_buffer::Parameters,
        )?;

        context
            .enter_module(
                encoder,
                &self.register_contributors,
                [
                    particle_flags.binding(),
                    particle_positions_and_collider_bits.binding(),
                    hash_table.binding(),
                    node_ids_and_collider_bits.binding(),
                    contributor_counts.binding(),
                    contributor_offsets.binding(),
                    contributors.binding(),
                ],
            )
            .dispatch_workgroups(x, y, z);

        Ok(Output {
            contributor_offsets,
            contributors,
            total_contributors,
        })
    }
}
