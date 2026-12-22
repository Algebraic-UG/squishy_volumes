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

use super::*;

/// Unlike [`wgpu::CommandEncoder::clear_buffer`], this is skipped once the frame time is reached.
pub struct ClearBuffer {
    clear_buffer: CompiledModule,

    workgroup_size: NonZeroU32,
    dispatch_limit: NonZeroU32,
}

#[derive(Clone, Copy)]
pub struct Settings {
    pub workgroup_size: NonZeroU32,
    pub dispatch_limit: NonZeroU32,
}

pub struct Parameters;

pub struct Input {
    pub buffer: Allocation,
}

pub struct Output;

impl PipelinePart for ClearBuffer {
    type Settings = Settings;
    type Parameters = Parameters;
    type Input = Input;
    type Output = Output;

    fn new(
        context: &mut GpuContext,
        Settings {
            workgroup_size,
            dispatch_limit,
        }: Settings,
    ) -> Result<Self, PipelineError> {
        let_compiled_module!(
            clear_buffer,
            CompiledModuleSettings {
                context,
                workgroup_size,
                bind_group_entries: [(u32::MIN_BINDING_SIZE, false)],
                immediate_size: 0,
                constants: []
            }
        );

        Ok(Self {
            clear_buffer,
            workgroup_size,
            dispatch_limit,
        })
    }

    fn record(
        &self,
        context: &mut GpuContext,
        encoder: &mut CommandEncoder,
        Input { buffer }: Input,
        _: Parameters,
    ) -> Result<Output, Error> {
        let [x, y, z] = Indirect::new(DispatchSettings {
            workgroup_size: self.workgroup_size,
            dispatch_limit: self.dispatch_limit,
            len: buffer.len::<u32>().get() as u32,
        })
        .direct();

        context
            .enter_module(encoder, &self.clear_buffer, [buffer.binding()])
            .dispatch_workgroups(x, y, z);

        Ok(Output)
    }
}
