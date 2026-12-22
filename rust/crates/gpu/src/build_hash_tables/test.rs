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
use rustc_hash::FxHashMap;

use super::*;

fn check(settings: Settings, node_ids_and_collider_bits: &[NodeIdAndColliderBits]) {
    let OutputData {
        hash_table,
        hash_table_multi,
        multi_counts,
    } = run(settings, node_ids_and_collider_bits);

    println!("num_nodes: {}", node_ids_and_collider_bits.len());
    assert_eq!(multi_counts.len(), node_ids_and_collider_bits.len());

    assert_eq!(
        hash_table.iter().filter(|entry| **entry != 0).count(),
        node_ids_and_collider_bits.len()
    );

    println!("multi_counts: {multi_counts:?}");

    check_hash_table_lookups(
        node_ids_and_collider_bits,
        node_ids_and_collider_bits,
        &hash_table,
        &hash_table_multi,
    );

    let mut counts: FxHashMap<Vector3<i32>, u32> = Default::default();
    for NodeIdAndColliderBits { node_id, .. } in node_ids_and_collider_bits {
        *counts.entry(*node_id).or_default() += 1;
    }
    let expected_multi_counts: Vec<u32> = node_ids_and_collider_bits
        .iter()
        .enumerate()
        .map(|(index, NodeIdAndColliderBits { node_id, .. })| {
            let representative =
                find_in_hash_table_multi(&hash_table_multi, node_ids_and_collider_bits, node_id);
            if representative == Some(index) {
                counts[node_id]
            } else {
                0
            }
        })
        .collect();

    assert_eq!(expected_multi_counts, multi_counts);
}

#[test]
fn test_single() {
    let positions = [PositionAndColliderBits {
        position: Vector3::zeros(),
        collider_bits: 0,
    }];
    let node_ids_and_collider_bits: Vec<_> = get_node_set(1., &positions).into_iter().collect();
    check(
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
            table_tries: 50,
        },
        &node_ids_and_collider_bits,
    );
}

#[test]
fn test_simple() {
    let positions = [
        Vector3::new(-0.5, -0.5, -0.5),
        Vector3::new(-0.5, -0.5, 0.5),
        Vector3::new(-0.5, 0.5, -0.5),
        Vector3::new(-0.5, 0.5, 0.5),
        Vector3::new(0.5, -0.5, -0.5),
        Vector3::new(0.5, -0.5, 0.5),
        Vector3::new(0.5, 0.5, -0.5),
        Vector3::new(0.5, 0.5, 0.5),
    ];
    let positions_and_collider_bits = positions
        .into_iter()
        .map(|position| PositionAndColliderBits {
            position,
            collider_bits: 0,
        })
        .collect::<Vec<_>>();
    let node_ids_and_collider_bits: Vec<_> = get_node_set(1.1, &positions_and_collider_bits)
        .into_iter()
        .collect();

    check(
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
            table_tries: 50,
        },
        &node_ids_and_collider_bits,
    );
}

#[test]
fn single_with_collider_bits() {
    let positions = COLLIDER_BIT_PATTERNS.map(|collider_bits| PositionAndColliderBits {
        position: Vector3::zeros(),
        collider_bits,
    });
    let node_ids_and_collider_bits: Vec<_> = get_node_set(1., &positions).into_iter().collect();
    check(
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
            table_tries: 50,
        },
        &node_ids_and_collider_bits,
    );
}

#[test]
fn simple_with_collider_bits() {
    let positions = [
        Vector3::new(-0.5, -0.5, -0.5),
        Vector3::new(-0.5, -0.5, 0.5),
        Vector3::new(-0.5, 0.5, -0.5),
        Vector3::new(-0.5, 0.5, 0.5),
        Vector3::new(0.5, -0.5, -0.5),
        Vector3::new(0.5, -0.5, 0.5),
        Vector3::new(0.5, 0.5, -0.5),
        Vector3::new(0.5, 0.5, 0.5),
    ];
    let positions_and_collider_bits = positions
        .into_iter()
        .zip(COLLIDER_BIT_PATTERNS.into_iter().cycle())
        .map(|(position, collider_bits)| PositionAndColliderBits {
            position,
            collider_bits,
        })
        .collect::<Vec<_>>();
    let node_ids_and_collider_bits: Vec<_> = get_node_set(1.1, &positions_and_collider_bits)
        .into_iter()
        .collect();

    check(
        Settings {
            workgroup_size: 64.try_into().unwrap(),
            dispatch_limit: (u16::MAX as u32).try_into().unwrap(),
            table_tries: 50,
        },
        &node_ids_and_collider_bits,
    );
}

fn run(settings: Settings, node_id_and_collider_bits: &[NodeIdAndColliderBits]) -> OutputData {
    let mut context = get_shared_context();

    let input = Input::new(
        context.device(),
        settings.clone(),
        node_id_and_collider_bits,
    )
    .unwrap();
    let build_hash_tables = BuildHashTables::new(&mut context, settings).unwrap();

    let mut encoder = context.device().create_command_encoder(&Default::default());

    let Output {
        hash_table,
        hash_table_multi,
        multi_counts,
    } = build_hash_tables
        .record(&mut context, &mut (&mut encoder).into(), input, Parameters)
        .unwrap();

    let downloads = DownloadsToHost::new(&context, [hash_table, hash_table_multi, multi_counts]);
    downloads.copy(&mut encoder);

    context.queue().submit([encoder.finish()]);

    let downloads = downloads.prep();

    context
        .device()
        .poll(wgpu::PollType::wait_indefinitely())
        .unwrap();

    let [hash_table, hash_table_multi, multi_counts] = downloads.try_into().unwrap();

    OutputData {
        hash_table: hash_table.to_vec().unwrap(),
        hash_table_multi: hash_table_multi.to_vec().unwrap(),
        multi_counts: multi_counts.to_vec().unwrap(),
    }
}
