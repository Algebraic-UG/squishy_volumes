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

mod api_impl;
#[cfg(test)]
mod cancellation_tests;
mod compute_thread;
mod context;
#[cfg(test)]
mod elastic_energy_tests;
mod error_code;
mod errors;
mod guard;
mod initialization;
#[cfg(test)]
mod overwrite_tests;
mod simulation;
mod simulation_input;
#[cfg(test)]
mod time_step_growth_tests;
mod validation;

pub use context::*;
pub use error_code::*;
pub use errors::*;
pub use simulation::*;
pub use simulation_input::*;
