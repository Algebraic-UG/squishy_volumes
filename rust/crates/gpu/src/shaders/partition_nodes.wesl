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

// Inspired by https://nosferalatu.com/SimpleGPUHashTable.html

import package::util::dispatch::get_global_index;
import package::util::status::TABLE_TRIES_EXCEEDED;
import package::util::grid::{PositionAndColliderBits, node_offset, position_to_low_node};
import package::util::murmur::murmur_of_node_id;

@group(0) @binding(0)
var<storage, read_write> positions_and_collider_bits: array<PositionAndColliderBits>;

@group(0) @binding(1)
var<storage, read_write> owns: array<u32>;

@group(0) @binding(2)
var<storage, read_write> hash_table: array<atomic<u32>>;

@group(0) @binding(3)
var<storage, read_write> status: atomic<u32>;

override WORKGROUP_SIZE: u32;
override SHADER_ID: u32;
override GRID_NODE_SIZE: f32;
override TABLE_TRIES: u32;

@compute @workgroup_size(WORKGROUP_SIZE)
fn main(
    @builtin(global_invocation_id) global_invocation_id: vec3<u32>,
    @builtin(num_workgroups) num_workgroups: vec3<u32>,
) {
    if is_error() {
        return;
    }
    var global_index = get_global_index(WORKGROUP_SIZE, num_workgroups, global_invocation_id);
    if global_index == 0 {
        set_shader_id();
    }
    if global_index >= arrayLength(&positions_and_collider_bits) {
        return;
    }

    let position_and_collider_bits = positions_and_collider_bits[global_index];
    let collider_bits = position_and_collider_bits.collider_bits;
    let low_node_id = position_to_low_node(GRID_NODE_SIZE, position_and_collider_bits.position);

    // table length must be a power of two
    let table_mask = arrayLength(&hash_table) - 1;
    let index_mask = (1u << 27) - 1;
    var own = 0u;
    for (var node = 0u; node < 27; node++) {
        let node_id = low_node_id + node_offset(node);
        let node_and_index = (node << 27) | (global_index + 1);

        let hash = murmur_of_node_id(node_id, collider_bits);

        var slot = hash & table_mask;
        var tries = 0u;
        loop {
            if tries > TABLE_TRIES {
                atomicOr(&status, TABLE_TRIES_EXCEEDED);
                return;
            }

            // The weak exchange may fail spuriously (Metal emits a weak CAS), so an empty slot is retried.
            var result = atomicCompareExchangeWeak(&hash_table[slot], 0, node_and_index);
            while !result.exchanged && result.old_value == 0 {
                result = atomicCompareExchangeWeak(&hash_table[slot], 0, node_and_index);
            }

            if result.exchanged {
                own |= 1u << node;
                break;
            }

            let old_node: u32 = result.old_value >> 27;

            let old_index = (result.old_value & index_mask) - 1;
            let old_position_and_collider_bits = positions_and_collider_bits[old_index];
            if old_position_and_collider_bits.collider_bits != position_and_collider_bits.collider_bits {
                continue;
            }

            let old_node_id = position_to_low_node(GRID_NODE_SIZE, old_position_and_collider_bits.position) + node_offset(old_node);
            if all(old_node_id == node_id) {
                break;
            }

            continuing {
                slot += 1;
                slot &= table_mask;
                tries += 1;
            }
        }
    }

    owns[global_index] = own;
}

fn is_error() -> bool {
    return (atomicLoad(&status) & 0x0000FFFFu) != 0;
}

fn set_shader_id() {
    atomicAnd(&status, 0x0000FFFFu);
    atomicOr(&status, SHADER_ID << 16);
}
