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

#[repr(C)]
#[derive(
    Clone,
    Copy,
    bytemuck::Zeroable,
    bytemuck::Pod,
    Debug,
    PartialEq,
    serde::Serialize,
    serde::Deserialize,
)]
pub struct ParticleFlags(pub u32);

bitflags::bitflags! {
    impl ParticleFlags: u32{
        const IS_SOLID = 1 << 0;
        const IS_FLUID = 1 << 1;
        const USE_VISCOSITY = 1 << 2;
        const USE_SAND_ALPHA = 1 << 3;
        const HAS_GOAL = 1 << 4;
        const IS_ACTIVE = 1 << 5;
        const FAILED = 1 << 6;
        const USE_DAMAGE = 1 << 7;
        const DAMAGE_IS_PERMANENT = 1 << 8;
        const DAMAGE_TO_LIQUID = 1 << 9;
        const IS_BROKEN = 1 << 10;
    }
}

impl ParticleFlags {
    pub fn overwritten(self, mask: u32, values: u32) -> Self {
        Self((self.0 & !mask) | (values & mask))
    }
}

impl Default for ParticleFlags {
    fn default() -> Self {
        Self::IS_ACTIVE
    }
}
