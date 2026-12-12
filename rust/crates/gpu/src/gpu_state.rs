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

use std::{
    collections::BTreeMap,
    iter::repeat_n,
    mem::{swap, take},
    num::NonZeroU32,
    path::PathBuf,
    time::Duration,
};

use nalgebra::{Matrix1x3, Matrix3, Matrix4, Matrix4x3, Vector3, Vector4, stack};
use squishy_volumes_file_frame::{
    IoState, IoStateError, ParticleObjectError, ParticlesObject, combine_matrices, two_f32_to_u32,
    u32_to_two_f32,
};
use squishy_volumes_file_input::{
    BulkAttribute, FrameBulkParticles, FrameVerificationError, Header, Object, ObjectParticles,
    OwnedFrameBulk,
};
use squishy_volumes_util::{
    AnimatedGlobals, ParticleFlags, ParticleParameters, SplitParameters, TIME_STEP_HISTORY_LENGTH,
    attribute, cap_max_time_step, latest_time_step_limits, limit_time_step_by_collider_velocities,
};
use squishy_volumes_xpu::{FrameInput, Harness, SolverError};

use crate::{
    elastic::Elastic,
    step::{VariableParticleInput, VariableParticleInputData},
    time_step_limits::TimeStepLimits,
};

use super::*;

struct PendingInput {
    animated_globals: AnimatedGlobals,
    globals: Allocation,
    next_collider_input: Option<step::ColliderInput>,
    particle_updates: Vec<PendingParticleUpdate>,
    host_updates: Vec<HostUpdate>,
}

struct PendingParticleUpdate {
    buffer: ParticleBuffer,
    layout: WordLayout,
    source: Allocation,
    mask: Option<Allocation>,
    offset: u32,
}

struct HostUpdate {
    offset: usize,
    values: HostValues,
}

enum HostValues {
    InitialPositions(Vec<[f32; 3]>),
    GoalPositions(Vec<[f32; 3]>),
    GoalStiffnesses(Vec<f32>),
}

#[derive(Clone, Copy)]
enum ParticleBuffer {
    Flags,
    Parameters,
    PositionsAndColliderBits,
    PositionGradients,
    Velocities,
    Goals,
}

#[derive(Clone, Copy)]
struct WordLayout {
    stride: u32,
    first: u32,
    words: u32,
}

pub struct GpuState {
    animated_globals: AnimatedGlobals,

    gpu_context: GpuContext,

    write_words: WriteWords,
    pipeline_part: Step,
    elastic: Elastic,

    step_input: step::Input,

    pending_input: Option<PendingInput>,

    max_num_grid_nodes: NonZeroU32,

    max_time_step: f32,
    steps_per_frame: u32,
    recorded_steps: u32,
    time_step_history: Vec<f32>,
    last_frame_substeps: u32,

    frame_input: FrameInput,

    // if we need to redo the frame
    variable_particle_input_backup: VariableParticleInputBackup,

    initial_positions: Vec<[f32; 3]>,
    goal_positions: Vec<[f32; 3]>,
    goal_stiffnesses: Vec<f32>,

    profile_data_csv_writer: Option<ProfileDataCsvWriter>,
}

struct VariableParticleInputBackup {
    flags: Vec<ParticleFlags>,
    parameters: Vec<ParticleParameters>,
    positions_and_collider_bits: Vec<PositionAndColliderBits>,
    position_gradients: Vec<Matrix4x3<f32>>,
    velocities: Vec<Vector4<f32>>,
    velocity_gradients: Vec<Matrix4x3<f32>>,
}
impl VariableParticleInputBackup {
    fn new(io_state: &mut IoState) -> Result<VariableParticleInputBackup, IoStateError> {
        tracing::info!("preparing variable particle data for transfer");
        let positions_and_collider_bits: Vec<PositionAndColliderBits> = io_state
            .collect::<attribute::Position>()?
            .zip(io_state.collect::<attribute::ColliderBits>()?)
            .map(|(position, collider_bits)| PositionAndColliderBits {
                position: position.into(),
                collider_bits: two_f32_to_u32(collider_bits),
            })
            .collect();

        #[allow(clippy::toplevel_ref_arg)]
        let position_gradients: Vec<Matrix4x3<f32>> = combine_matrices(
            io_state.collect::<attribute::PositionGradientX>()?,
            io_state.collect::<attribute::PositionGradientY>()?,
            io_state.collect::<attribute::PositionGradientZ>()?,
        )
        .map(Into::<Matrix3<f32>>::into)
        .map(|m| stack![m; Matrix1x3::zeros()])
        .collect();

        let velocities: Vec<Vector4<f32>> = io_state
            .collect::<attribute::Velocity>()?
            .map(Into::<Vector3<f32>>::into)
            .map(|p| p.push(0.))
            .collect();

        #[allow(clippy::toplevel_ref_arg)]
        let velocity_gradients: Vec<Matrix4x3<f32>> = combine_matrices(
            io_state.collect::<attribute::VelocityGradientX>()?,
            io_state.collect::<attribute::VelocityGradientY>()?,
            io_state.collect::<attribute::VelocityGradientZ>()?,
        )
        .map(Into::<Matrix3<f32>>::into)
        .map(|m| stack![m; Matrix1x3::zeros()])
        .collect();

        let flags: Vec<_> = io_state
            .collect::<attribute::Flags>()?
            .map(two_f32_to_u32)
            .map(ParticleFlags)
            .collect();

        let parameters = SplitParameters {
            density: io_state.collect::<attribute::Density>()?.collect(),
            initial_size: io_state.collect::<attribute::InitialSize>()?.collect(),
            viscosity_dynamic: io_state.collect::<attribute::ViscosityDynamic>()?.collect(),
            viscosity_bulk: io_state.collect::<attribute::ViscosityBulk>()?.collect(),
            youngs_modulus: io_state.collect::<attribute::YoungsModulus>()?.collect(),
            poissons_ratio: io_state.collect::<attribute::PoissonsRatio>()?.collect(),
            sand_alpha: io_state.collect::<attribute::SandAlpha>()?.collect(),
            bulk_modulus: io_state.collect::<attribute::BulkModulus>()?.collect(),
            exponent: io_state.collect::<attribute::Exponent>()?.collect(),
        }
        .to_zipped()
        .collect::<Vec<_>>();

        let _ = io_state.collect::<attribute::ElasticEnergy>()?;

        for p in io_state.particle_objects.values() {
            if !p.attributes.is_empty() {
                tracing::error!(?p.attributes);
                panic!("Missed attrbiutes");
            }
        }

        Ok(Self {
            flags,
            parameters,
            positions_and_collider_bits,
            position_gradients,
            velocities,
            velocity_gradients,
        })
    }

    fn to_data(&self, device: &wgpu::Device) -> Result<VariableParticleInput, Error> {
        VariableParticleInput::new(
            device,
            VariableParticleInputData {
                particle_flags: &self.flags,
                particle_parameters: &self.parameters,
                particle_positions_and_collider_bits: &self.positions_and_collider_bits,
                particle_position_gradients: &self.position_gradients,
                particle_velocities: &self.velocities,
                particle_velocity_gradients: &self.velocity_gradients,
            },
        )
    }
}

pub const BYTES_PER_GRID_NODE: u64 = 300;

impl GpuState {
    pub fn new(
        frame: usize,
        mut io_state: IoState,
        input_reader: squishy_volumes_file_input::InputReader,
        gpu: String,
        harness: &Harness,
        max_time_step: f32,
        profiling_output_file: Option<PathBuf>,
    ) -> Result<Self, Error> {
        tracing::info!("setting up GPU state");

        let harness = harness.scope("Setting up GPU State".to_string(), 5.try_into().unwrap())?;
        io_state.convert_to_simulation_units(input_reader.header().consts.simulation_scale);
        let time = io_state.time;
        let animated_globals = io_state.animated_globals;
        let time_step_history = latest_time_step_limits(&io_state.time_step_history).to_vec();

        let frame_input = FrameInput::new(input_reader, take(&mut io_state.collider), frame, time)
            .map_err(SolverError::PrepareInput)?;
        let consts = &frame_input.header().consts;
        let max_time_step = cap_max_time_step(max_time_step, consts.seconds_per_frame());

        let num_particles = frame_input.header().total_particles;
        let max_num_grid_nodes: NonZeroU32 = (num_particles as u32).max(1000).try_into().unwrap();

        tracing::info!(max_num_grid_nodes, "this is the limit for now");

        // This will most likely be wrong the first time
        let steps_per_frame =
            (1. / (consts.frames_per_second as f32 * max_time_step)).ceil() as u32;
        tracing::info!(steps_per_frame, "first estimate");

        let mut gpu_context = GpuContext::new(Some(gpu))?;
        harness.step()?;

        tracing::info!("setting up GPU allocators");
        gpu_context.setup_allocator(
            Some(&harness),
            max_num_grid_nodes.get() as u64 * BYTES_PER_GRID_NODE,
            "main allocator",
            false,
        )?;
        gpu_context.setup_indirect_allocator(2048, "indirect allocator", false)?;
        harness.step()?;

        let dispatch_limit = gpu_context
            .device()
            .limits()
            .max_compute_workgroups_per_dimension
            .try_into()
            .unwrap();
        let workgroup_size = 64.try_into().unwrap(); // TODO: make configurable?

        let write_words = WriteWords::new(
            &mut gpu_context,
            write_words::Settings {
                workgroup_size,
                dispatch_limit,
            },
        )?;
        let pipeline_part = Step::new(
            &mut gpu_context,
            step::Settings {
                workgroup_size,
                dispatch_limit,
                grid_node_size: consts.scaled_grid_node_size(),
                frames_per_second: consts.frames_per_second,
                forget_distance: consts.forget_distance(),
                accept_distance: consts.accept_distance(),
                max_time_step,
                time_step_history_length: TIME_STEP_HISTORY_LENGTH,
                table_tries: 50, // TODO: make configurable?
                domain_min: consts.scaled_domain_min().into(),
                domain_max: consts.scaled_domain_max().into(),
            },
        )?;
        let elastic = Elastic::new(&mut gpu_context, elastic::Settings { workgroup_size })?;
        harness.step()?;

        let device = gpu_context.device();

        tracing::info!(num_particles, "preparing particles for transfer");
        let indirect = Indirect::new(DispatchSettings {
            workgroup_size,
            dispatch_limit,
            len: num_particles as u32,
        });

        let initial_positions: Vec<[f32; 3]> = io_state
            .collect::<attribute::InitialPosition>()
            .map_err(SolverError::ReadState)?
            .collect();
        let goal_positions: Vec<[f32; 3]> = io_state
            .collect::<attribute::GoalPosition>()
            .map_err(SolverError::ReadState)?
            .collect();
        let goal_stiffnesses: Vec<f32> = io_state
            .collect::<attribute::GoalStiffness>()
            .map_err(SolverError::ReadState)?
            .collect();

        let variable_particle_input_backup =
            VariableParticleInputBackup::new(&mut io_state).map_err(SolverError::ReadState)?;

        harness.step()?;

        tracing::info!("creating particle allocations");

        let start_time = frame_input.seconds_into_frame() as f32;

        let step_input = {
            let time = Allocation::new(device, "time", &[start_time])?;
            let step = Allocation::new(device, "step", &[0])?;

            let globals = Allocation::new(device, "globals", &[animated_globals])?;

            let indirect_particles = Allocation::new(device, "indirect_particles", &[indirect])?;
            let indirect_grid_nodes =
                Allocation::new(device, "indirect_grid_nodes", &[Indirect::default()])?;

            let particle_goals: Vec<Goal> = goal_positions
                .iter()
                .zip(&goal_stiffnesses)
                .map(|(position, stiffness)| Goal {
                    position: Vector3::from(*position),
                    stiffness: *stiffness,
                })
                .collect();
            let particle_goals = Allocation::new(device, "particle_goals", &particle_goals)?;
            let variable_particle_input = variable_particle_input_backup.to_data(device)?;

            let collider_input = get_collider_input(device, &frame_input)?;

            let limits_over_time =
                limits_over_time_starting_with(device, &time_step_history, steps_per_frame)?;

            step::Input {
                time,
                step,

                globals,

                indirect_particles,
                indirect_grid_nodes,

                particle_goals,

                variable_particle_input,

                collider_input,

                limits_over_time,
            }
        };

        let profile_data_csv_writer = profiling_output_file
            .map(ProfileDataCsvWriter::new)
            .transpose()
            .map_err(Error::CreateProfilingCsv)?;

        harness.step()?;

        Ok(Self {
            animated_globals,
            gpu_context,
            write_words,
            pipeline_part,
            elastic,
            step_input,
            pending_input: None,
            max_num_grid_nodes,
            recorded_steps: 0,
            max_time_step,
            time_step_history,
            last_frame_substeps: 0,
            steps_per_frame,
            frame_input,
            variable_particle_input_backup,
            initial_positions,
            goal_positions,
            goal_stiffnesses,
            profile_data_csv_writer,
        })
    }
}

fn get_collider_input(
    device: &wgpu::Device,
    frame_input: &FrameInput,
) -> Result<Option<step::ColliderInput>, Error> {
    if frame_input.topology().is_empty() {
        return Ok(None);
    }

    let topology = frame_input.topology();
    let num_triangles = topology.triangle_indices().len();
    let num_vertices = topology.vertex_triangle_lists().len();
    tracing::info!(num_vertices, num_triangles, "preparing mesh for transfer");

    let vertex_positions_start: Vec<Vector4<f32>> = frame_input
        .collider_start()
        .vertex_positions
        .iter()
        .map(|p| p.push(0.))
        .collect();
    let vertex_positions_end: Vec<Vector4<f32>> = frame_input
        .collider_end()
        .vertex_positions
        .iter()
        .map(|p| p.push(0.))
        .collect();
    let vertex_velocities: Vec<Vector4<f32>> = frame_input
        .vertex_velocities()
        .iter()
        .map(|v| v.push(0.))
        .collect();
    let time_step_by_collider = limit_time_step_by_collider_velocities(
        frame_input.vertex_velocities().iter().copied(),
        frame_input.header().consts.scaled_grid_node_size(),
    )
    .unwrap_or(f32::MAX);

    let vertex_triangle_lists = topology.vertex_triangle_lists();
    let vertex_triangle_offsets = prefix_sum_on_cpu(
        &vertex_triangle_lists
            .iter()
            .map(|v| v.len() as u32)
            .collect::<Vec<_>>(),
    );
    let vertex_triangle_lists: Vec<u32> = vertex_triangle_lists
        .iter()
        .flat_map(|list| list.iter().cloned())
        .collect();

    tracing::info!("creating mesh allocations");
    let vertex_positions_start =
        Allocation::new(device, "vertex_positions_start", &vertex_positions_start)?;
    let vertex_positions_end =
        Allocation::new(device, "vertex_positions_end", &vertex_positions_end)?;
    let vertex_velocities = Allocation::new(device, "vertex_velocities", &vertex_velocities)?;
    let vertex_triangle_offsets =
        Allocation::new(device, "vertex_triangle_offsets", &vertex_triangle_offsets)?;
    let vertex_triangle_lists = if vertex_triangle_lists.is_empty() {
        tracing::warn!("all vertices are on open edges");
        None
    } else {
        Some(Allocation::new(
            device,
            "vertex_triangle_lists",
            &vertex_triangle_lists,
        )?)
    };

    let triangle_indices =
        Allocation::new(device, "triangle_indices", topology.triangle_indices())?;
    let triangle_collider =
        Allocation::new(device, "triangle_collider", topology.triangle_collider())?;
    let triangle_opposites =
        Allocation::new(device, "triangle_opposites", topology.triangle_opposites())?;

    let triangle_frictions = Allocation::new(
        device,
        "triangle_frictions",
        &frame_input.collider_start().triangle_frictions,
    )?;

    let num_bvh_levels = frame_input.bvh().level();
    let num_bvh_nodes = frame_input.bvh().nodes().len();
    tracing::info!(num_bvh_levels, num_bvh_nodes, "creating bvh allocations");
    let bvh = BoundingVolumeHierarchyAllocations::new(
        device,
        frame_input.header().consts.scaled_leaf_size(),
        frame_input.bvh(),
    )?;

    Ok(Some(step::ColliderInput {
        vertex_positions_start,
        vertex_positions_end,
        vertex_velocities,
        vertex_triangle_offsets,
        vertex_triangle_lists,
        triangle_indices,
        triangle_collider,
        triangle_opposites,
        triangle_frictions,
        bvh,
        time_step_by_collider,
    }))
}

pub struct GpuRunParameters {
    pub adaptive_time_steps: bool,
    pub store_bvh: bool,
    pub store_grid: bool,
}

impl GpuState {
    pub fn produce_next_state(
        &mut self,
        harness: &squishy_volumes_xpu::Harness,
        gpu_run_parameters: GpuRunParameters,
    ) -> Result<(squishy_volumes_file_frame::IoState, Result<(), Error>), Error> {
        squishy_volumes_util::profile!("produce_next_state");

        let start_time = self.frame_input.seconds_into_frame() as f32;
        tracing::info!(start_time);

        self.produce_next_state_from(harness, gpu_run_parameters, start_time)
    }

    pub fn last_frame_substeps(&self) -> u32 {
        self.last_frame_substeps
    }

    // Redoing a frame has to reuse the start time,
    // the frame input has already moved on to the next frame by then.
    fn produce_next_state_from(
        &mut self,
        harness: &squishy_volumes_xpu::Harness,
        gpu_run_parameters @ GpuRunParameters {
            adaptive_time_steps,
            store_bvh,
            store_grid,
        }: GpuRunParameters,
        start_time: f32,
    ) -> Result<(squishy_volumes_file_frame::IoState, Result<(), Error>), Error> {
        self.step_input.time = Allocation::new(self.gpu_context.device(), "time", &[start_time])?;
        self.step_input.step = Allocation::new(self.gpu_context.device(), "step", &[0])?;
        self.step_input.limits_over_time = limits_over_time_starting_with(
            self.gpu_context.device(),
            &self.time_step_history,
            self.steps_per_frame,
        )?;

        let mut encoder = self
            .gpu_context
            .device()
            .create_command_encoder(&Default::default());

        let mut profiler =
            wgpu_profiler::GpuProfiler::new(self.gpu_context.device(), Default::default()).unwrap();

        let mut redo_frame = false;
        let mut buffered_error = Ok(());
        let mut mapped_downloads;

        self.recorded_steps = 0;
        if let Some(profile_data_csv_writer) = self.profile_data_csv_writer.as_mut() {
            profile_data_csv_writer.clear();
        }

        let pending_input = loop {
            let (output, new_recorded_steps) =
                self.record_steps(harness, adaptive_time_steps, &mut encoder, &profiler)?;

            profiler.resolve_queries(&mut encoder);

            let pending_input = if let Some(prepared) = self.pending_input.take() {
                prepared
            } else {
                self.prepare_pending_input()?
            };
            self.record_pending_input(&mut encoder, &pending_input)?;

            let downloads = Downloads::new(self, store_grid, output);
            downloads.copy(&mut encoder);

            tracing::info!("submit final");
            let mut tmp = self
                .gpu_context
                .device()
                .create_command_encoder(&Default::default());
            swap(&mut encoder, &mut tmp);
            self.gpu_context.queue().submit([tmp.finish()]);

            profiler.end_frame().unwrap();

            let downloads_ready = downloads.prep();

            self.wait_for_gpu(harness)?;

            tracing::info!("download");

            mapped_downloads = downloads_ready.into_mapped()?;

            let num_grid_nodes = mapped_downloads.indirect_nodes.len;
            tracing::info!(self.max_num_grid_nodes, num_grid_nodes);

            if let Some(profile_data_csv_writer) = self.profile_data_csv_writer.as_mut() {
                profile_data_csv_writer
                    .buffer_data(&self.gpu_context, &mut profiler, new_recorded_steps)
                    .map_err(Error::CollectProfilingData)?;
            }

            let result = mapped_downloads.status.to_result(&self.gpu_context);
            self.gpu_context.reset_status()?;
            match result {
                Ok(StepOutcome::FrameTimeReached) => {}
                Ok(StepOutcome::Continue) => {
                    tracing::info!("Frame wasn't finished");
                    self.steps_per_frame *= 2;
                    let limits_over_time = Allocation::new(
                        self.gpu_context.device(),
                        "limits_over_time",
                        &vec![
                            TimeStepLimits::default();
                            limits_over_time_len(self.steps_per_frame)
                        ],
                    )?;
                    encoder.copy_buffer_to_buffer(
                        self.step_input.limits_over_time.buffer(),
                        self.step_input.limits_over_time.offset(),
                        limits_over_time.buffer(),
                        limits_over_time.offset(),
                        Some(self.step_input.limits_over_time.size().get()),
                    );
                    self.step_input.limits_over_time = limits_over_time;
                    self.pending_input = Some(pending_input);
                    continue;
                }
                Err(Error::Shader {
                    reporting_shader,
                    source: ShaderError::IndirectLimitExceeded,
                }) => {
                    tracing::warn!(
                        reporting_shader,
                        "The number of grid nodes is larger than expected."
                    );
                    redo_frame = true;
                }
                Err(Error::Shader {
                    reporting_shader,
                    source: ShaderError::TableTriesExceeded,
                }) => {
                    tracing::warn!(reporting_shader, "The hash table appears to be too small.");
                    redo_frame = true;
                }
                Err(
                    error @ Error::Shader {
                        reporting_shader,
                        source: ShaderError::ParticleCloseToInverted,
                    },
                ) => {
                    tracing::warn!(reporting_shader, "A particle is too close to inversion.");
                    buffered_error = Err(error);
                }
                Err(error) => return Err(error),
            };
            break pending_input;
        };

        if redo_frame {
            if self.max_num_grid_nodes.get() as usize
                >= self.frame_input.header().total_particles * 27
            {
                return Err(Error::MaxGridNodesExceeded);
            }

            self.max_num_grid_nodes = (self.max_num_grid_nodes.get() * 2).try_into().unwrap();
            tracing::warn!(self.max_num_grid_nodes, "The frame needs to be redone");

            self.step_input.variable_particle_input = self
                .variable_particle_input_backup
                .to_data(self.gpu_context.device())?;

            self.gpu_context.resize_allocator(
                self.max_num_grid_nodes.get() as u64 * BYTES_PER_GRID_NODE,
                false,
            )?;
            self.pending_input = Some(pending_input);
            return self.produce_next_state_from(harness, gpu_run_parameters, start_time);
        }

        let elastic_energies = self.download_elastic_energies(harness)?;

        let MappedDownloads {
            status: _,
            time,
            step,
            limits_over_time,
            indirect_nodes,
            particle_flags,
            particle_parameters,
            particle_positions_and_collider_bits,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
            grid,
        } = mapped_downloads;

        let seconds_per_frame = self.frame_input.header().consts.seconds_per_frame();
        self.frame_input
            .set_seconds_into_frame(time as f64 - seconds_per_frame);
        self.last_frame_substeps = step;
        let history: Vec<f32> = if adaptive_time_steps {
            let written = self.time_step_history.len() + step as usize;
            limits_over_time[..written]
                .iter()
                .map(TimeStepLimits::time_step)
                .collect()
        } else {
            self.time_step_history
                .iter()
                .copied()
                .chain(repeat_n(self.max_time_step, step as usize))
                .collect()
        };
        self.time_step_history = latest_time_step_limits(&history).to_vec();
        for HostUpdate { offset, values } in pending_input.host_updates {
            match values {
                HostValues::InitialPositions(values) => {
                    copy_at(&mut self.initial_positions, offset, &values)
                }
                HostValues::GoalPositions(values) => {
                    copy_at(&mut self.goal_positions, offset, &values)
                }
                HostValues::GoalStiffnesses(values) => {
                    copy_at(&mut self.goal_stiffnesses, offset, &values)
                }
            }
        }
        self.animated_globals = pending_input.animated_globals;
        self.step_input.globals = pending_input.globals;
        self.step_input.collider_input = pending_input.next_collider_input;

        if let Some(profile_data_csv_writer) = self.profile_data_csv_writer.as_mut() {
            profile_data_csv_writer
                .write_frame(self.frame_input.time()..self.frame_input.time() + seconds_per_frame)
                .map_err(Error::WriteProfilingCsv)?;
        };

        self.variable_particle_input_backup.flags = particle_flags;
        self.variable_particle_input_backup.parameters = particle_parameters;
        self.variable_particle_input_backup
            .positions_and_collider_bits = particle_positions_and_collider_bits;
        self.variable_particle_input_backup.position_gradients = particle_position_gradients;
        self.variable_particle_input_backup.velocities = particle_velocities;
        self.variable_particle_input_backup.velocity_gradients = particle_velocity_gradients;

        let particle_objects = self
            .frame_input
            .header()
            .objects
            .iter()
            .filter_map(|(name, object)| {
                if let Object::Particles(object) = object {
                    Some((name, object))
                } else {
                    None
                }
            })
            .map(|(name, object)| {
                let ObjectParticles {
                    particle_range,
                    alembic_attributes,
                } = object;
                let ps = &self.variable_particle_input_backup;
                let mut pt = ParticlesObject {
                    num_particles: particle_range.len(),
                    alembic_attributes: alembic_attributes.clone(),
                    attributes: Default::default(),
                };
                let r = || particle_range.clone();

                // TODO: multi threading
                use attribute as a;
                (|| {
                    pt.insert_attr::<a::ElasticEnergy>(elastic_energies[r()].iter().copied())?;
                    pt.insert_attr::<a::InitialPosition>(
                        self.initial_positions[r()].iter().copied(),
                    )?;
                    pt.insert_attr::<a::GoalPosition>(self.goal_positions[r()].iter().copied())?;
                    pt.insert_attr::<a::GoalStiffness>(self.goal_stiffnesses[r()].iter().copied())?;

                    pt.insert_attr::<a::Flags>(
                        ps.flags[r()].iter().map(|flag| u32_to_two_f32(flag.0)),
                    )?;
                    pt.insert_attr::<a::ColliderBits>(
                        ps.positions_and_collider_bits[r()]
                            .iter()
                            .map(|p| u32_to_two_f32(p.collider_bits)),
                    )?;

                    pt.insert_attr::<a::Density>(ps.parameters[r()].iter().map(|p| p.density))?;
                    pt.insert_attr::<a::InitialSize>(
                        ps.parameters[r()].iter().map(|p| p.initial_size),
                    )?;
                    pt.insert_attr::<a::ViscosityDynamic>(
                        ps.parameters[r()].iter().map(|p| p.viscosity_dynamic),
                    )?;
                    pt.insert_attr::<a::ViscosityBulk>(
                        ps.parameters[r()].iter().map(|p| p.viscosity_bulk),
                    )?;
                    pt.insert_attr::<a::YoungsModulus>(
                        ps.parameters[r()].iter().map(|p| p.youngs_modulus),
                    )?;
                    pt.insert_attr::<a::PoissonsRatio>(
                        ps.parameters[r()].iter().map(|p| p.poissons_ratio),
                    )?;
                    pt.insert_attr::<a::SandAlpha>(
                        ps.parameters[r()].iter().map(|p| p.sand_alpha),
                    )?;
                    pt.insert_attr::<a::BulkModulus>(
                        ps.parameters[r()].iter().map(|p| p.bulk_modulus),
                    )?;
                    pt.insert_attr::<a::Exponent>(
                        ps.parameters[r()].iter().map(|p| p.exponent as f32),
                    )?;

                    pt.insert_attr::<a::Position>(
                        ps.positions_and_collider_bits[r()]
                            .iter()
                            .map(|p| p.position.into()),
                    )?;
                    pt.insert_attr::<a::PositionGradientX>(
                        ps.position_gradients[r()]
                            .iter()
                            .map(|p| p.column(0).xyz().into()),
                    )?;
                    pt.insert_attr::<a::PositionGradientY>(
                        ps.position_gradients[r()]
                            .iter()
                            .map(|p| p.column(1).xyz().into()),
                    )?;
                    pt.insert_attr::<a::PositionGradientZ>(
                        ps.position_gradients[r()]
                            .iter()
                            .map(|p| p.column(2).xyz().into()),
                    )?;

                    pt.insert_attr::<a::Velocity>(
                        ps.velocities[r()].iter().map(|v| v.xyz().into()),
                    )?;
                    pt.insert_attr::<a::VelocityGradientX>(
                        ps.velocity_gradients[r()]
                            .iter()
                            .map(|p| p.column(0).xyz().into()),
                    )?;
                    pt.insert_attr::<a::VelocityGradientY>(
                        ps.velocity_gradients[r()]
                            .iter()
                            .map(|p| p.column(1).xyz().into()),
                    )?;
                    pt.insert_attr::<a::VelocityGradientZ>(
                        ps.velocity_gradients[r()]
                            .iter()
                            .map(|p| p.column(2).xyz().into()),
                    )?;

                    Ok::<_, ParticleObjectError>(())
                })()
                .map_err(|error| error.attach_name(name))?;

                Ok::<_, IoStateError>((name.clone(), pt))
            })
            .collect::<Result<BTreeMap<_, _>, _>>()
            .map_err(SolverError::StoreState)?;

        let collider = self.frame_input.collider_start().to_io_collider();
        let bvh = store_bvh.then(|| self.frame_input.bvh().clone());
        let grid_nodes = grid.map(
            |MappedDownloadsGrid {
                 node_ids_and_collider_bits,
                 node_momentums,
             }| {
                let num_grid_nodes = indirect_nodes.len as usize;
                let node_ids = node_ids_and_collider_bits
                    .iter()
                    .take(num_grid_nodes)
                    .map(|node_id_and_collider_bits| node_id_and_collider_bits.node_id.into())
                    .collect();
                let collider_bits = node_ids_and_collider_bits
                    .iter()
                    .take(num_grid_nodes)
                    .map(|node_id_and_collider_bits| node_id_and_collider_bits.collider_bits)
                    .collect();
                let masses = node_momentums
                    .iter()
                    .take(num_grid_nodes)
                    .map(|momentum| momentum.w)
                    .collect();
                let velocites = node_momentums
                    .iter()
                    .take(num_grid_nodes)
                    .map(|momentum| {
                        if momentum.w != 0. {
                            momentum.xyz() / momentum.w
                        } else {
                            Vector3::zeros()
                        }
                        .into()
                    })
                    .collect();
                squishy_volumes_file_frame::GridNodes {
                    node_ids,
                    collider_bits,
                    masses,
                    velocites,
                }
            },
        );

        let mut io_state = IoState {
            time: self.frame_input.time(),
            animated_globals: self.animated_globals,
            particle_objects,
            collider,
            time_step_history: self.time_step_history.clone(),
            bvh,
            grid_nodes,
        };
        io_state.convert_to_io_units(self.frame_input.header().consts.simulation_scale);

        Ok((io_state, buffered_error))
    }

    fn prepare_pending_input(&mut self) -> Result<PendingInput, Error> {
        let Some(next_input_frame) = self.frame_input.next_input_frame() else {
            self.frame_input
                .load_next()
                .map_err(SolverError::LoadNextInput)?;
            return Ok(PendingInput {
                animated_globals: self.animated_globals,
                globals: self.step_input.globals.clone(),
                next_collider_input: self.step_input.collider_input.clone(),
                particle_updates: Vec::new(),
                host_updates: Vec::new(),
            });
        };

        let globals = Allocation::new(
            self.gpu_context.device(),
            "globals",
            &[next_input_frame.animated_globals],
        )?;

        let mut particle_updates = Vec::new();
        let mut host_updates = Vec::new();
        for bulk in next_input_frame.bulk {
            pending_updates(
                self.gpu_context.device(),
                self.frame_input.header(),
                &bulk,
                &mut particle_updates,
                &mut host_updates,
            )
            .map_err(|error| error.into_gpu_error(&self.frame_input))?;
        }

        self.frame_input
            .load_next()
            .map_err(SolverError::LoadNextInput)?;
        let next_collider_input = get_collider_input(self.gpu_context.device(), &self.frame_input)?;

        Ok(PendingInput {
            animated_globals: next_input_frame.animated_globals,
            globals,
            next_collider_input,
            particle_updates,
            host_updates,
        })
    }

    fn record_pending_input(
        &mut self,
        encoder: &mut wgpu::CommandEncoder,
        pending_input: &PendingInput,
    ) -> Result<(), Error> {
        for PendingParticleUpdate {
            buffer,
            layout:
                WordLayout {
                    stride,
                    first,
                    words,
                },
            source,
            mask,
            offset,
        } in &pending_input.particle_updates
        {
            let target = self.particle_buffer(*buffer).clone();
            self.write_words.record(
                &mut self.gpu_context,
                &mut encoder.into(),
                write_words::Input {
                    source: source.clone(),
                    mask: mask.clone(),
                    target,
                },
                write_words::Parameters {
                    offset: *offset,
                    stride: *stride,
                    first: *first,
                    words: *words,
                },
            )?;
        }
        Ok(())
    }

    fn particle_buffer(&self, buffer: ParticleBuffer) -> &Allocation {
        let variable = &self.step_input.variable_particle_input;
        match buffer {
            ParticleBuffer::Flags => &variable.particle_flags,
            ParticleBuffer::Parameters => &variable.particle_parameters,
            ParticleBuffer::PositionsAndColliderBits => {
                &variable.particle_positions_and_collider_bits
            }
            ParticleBuffer::PositionGradients => &variable.particle_position_gradients,
            ParticleBuffer::Velocities => &variable.particle_velocities,
            ParticleBuffer::Goals => &self.step_input.particle_goals,
        }
    }

    fn record_steps(
        &mut self,
        harness: &Harness,
        adaptive_time_steps: bool,
        encoder: &mut wgpu::CommandEncoder,
        profiler: &wgpu_profiler::GpuProfiler,
    ) -> Result<(step::Output, usize), Error> {
        tracing::info!(assumed_steps = self.steps_per_frame, "Recording steps");
        let mut new_recorded_steps = 0;
        loop {
            harness.check()?;
            let scope = profiler.scope("run_step", encoder);
            let output = self.pipeline_part.record(
                &mut self.gpu_context,
                &mut scope.into(),
                self.step_input.clone(),
                step::Parameters {
                    max_num_grid_nodes: self.max_num_grid_nodes,
                    current_step: self.time_step_history.len() as u32 + self.recorded_steps,
                    adaptive_time_steps,
                },
            )?;
            self.recorded_steps += 1;
            new_recorded_steps += 1;

            if self.recorded_steps == self.steps_per_frame || self.recorded_steps.is_multiple_of(10)
            {
                tracing::info!("submit");
                let mut tmp = self
                    .gpu_context
                    .device()
                    .create_command_encoder(&Default::default());
                swap(encoder, &mut tmp);
                self.gpu_context.queue().submit([tmp.finish()]);
            }

            if self.recorded_steps == self.steps_per_frame {
                break Ok((output, new_recorded_steps));
            }
        }
    }

    fn download_elastic_energies(&mut self, harness: &Harness) -> Result<Vec<f32>, Error> {
        let variable = &self.step_input.variable_particle_input;
        let input = elastic::Input {
            indirect: self.step_input.indirect_particles.clone(),
            position_gradients: variable.particle_position_gradients.clone(),
            particle_flags: variable.particle_flags.clone(),
            particle_parameters: variable.particle_parameters.clone(),
        };
        let mut encoder = self
            .gpu_context
            .device()
            .create_command_encoder(&Default::default());
        let elastic::Output { energies, .. } = self.elastic.record(
            &mut self.gpu_context,
            &mut (&mut encoder).into(),
            input,
            elastic::Parameters,
        )?;
        let downloads = DownloadsToHost::new(&self.gpu_context, [energies]);
        downloads.copy(&mut encoder);
        self.gpu_context.queue().submit([encoder.finish()]);
        let downloads_ready = downloads.prep();
        self.wait_for_gpu(harness)?;
        let [energies] = downloads_ready.try_into().unwrap();
        let energies =
            energies.map(|energy: &f32| if energy.is_finite() { *energy } else { 0. })?;
        self.gpu_context.reset_status()?;
        Ok(energies)
    }

    fn wait_for_gpu(&self, harness: &Harness) -> Result<(), Error> {
        tracing::info!("waiting on GPU");
        loop {
            match self.gpu_context.device().poll(wgpu::PollType::Wait {
                submission_index: None,
                timeout: Some(Duration::from_millis(100)),
            }) {
                Ok(_) => break Ok(()),
                Err(wgpu::PollError::Timeout) => {
                    harness.check()?;
                }
                error => {
                    error?;
                }
            }
        }
    }
}

struct Downloads {
    always: DownloadsToHost,
    grid: Option<DownloadsToHost>,
}

impl Downloads {
    fn new(gpu_state: &GpuState, store_grid: bool, output: step::Output) -> Self {
        let always = DownloadsToHost::new(
            &gpu_state.gpu_context,
            [
                gpu_state.gpu_context.status(),
                gpu_state.step_input.time.clone(),
                gpu_state.step_input.step.clone(),
                gpu_state.step_input.limits_over_time.clone(),
                gpu_state.step_input.indirect_grid_nodes.clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_flags
                    .clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_parameters
                    .clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_positions_and_collider_bits
                    .clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_position_gradients
                    .clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_velocities
                    .clone(),
                gpu_state
                    .step_input
                    .variable_particle_input
                    .particle_velocity_gradients
                    .clone(),
            ],
        );
        let grid = store_grid.then(|| {
            DownloadsToHost::new(
                &gpu_state.gpu_context,
                [output.node_ids_and_collider_bits, output.node_momentums],
            )
        });
        Self { always, grid }
    }

    fn copy(&self, encoder: &mut wgpu::CommandEncoder) {
        self.always.copy(encoder);
        if let Some(downloads_grid) = self.grid.as_ref() {
            downloads_grid.copy(encoder);
        }
    }

    fn prep(&self) -> DownloadsReady<'_> {
        let always = self.always.prep();
        let grid = self.grid.as_ref().map(DownloadsToHost::prep);
        DownloadsReady { always, grid }
    }
}

struct DownloadsReady<'a> {
    always: DownloadsToHostReady<'a>,
    grid: Option<DownloadsToHostReady<'a>>,
}

impl DownloadsReady<'_> {
    fn into_mapped(self) -> Result<MappedDownloads, Error> {
        let [
            status,
            time,
            step,
            limits_over_time,
            indirect_nodes,
            particle_flags,
            particle_parameters,
            particle_positions_and_collider_bits,
            particle_position_gradients,
            particle_velocities,
            particle_velocity_gradients,
        ] = self.always.try_into().unwrap();

        let grid = self
            .grid
            .map(|grid| {
                let [node_ids_and_collider_bits, node_momentums] = grid.try_into().unwrap();
                Ok::<_, Error>(MappedDownloadsGrid {
                    node_ids_and_collider_bits: node_ids_and_collider_bits.to_vec()?,
                    node_momentums: node_momentums.to_vec()?,
                })
            })
            .transpose()?;

        Ok(MappedDownloads {
            status: status.to_vec()?[0],
            limits_over_time: limits_over_time.to_vec()?,
            time: time.to_vec()?[0],
            step: step.to_vec()?[0],
            indirect_nodes: indirect_nodes.to_vec()?[0],
            particle_flags: particle_flags.to_vec()?,
            particle_parameters: particle_parameters.to_vec()?,
            particle_positions_and_collider_bits: particle_positions_and_collider_bits.to_vec()?,
            particle_position_gradients: particle_position_gradients.to_vec()?,
            particle_velocities: particle_velocities.to_vec()?,
            particle_velocity_gradients: particle_velocity_gradients.to_vec()?,
            grid,
        })
    }
}

struct MappedDownloads {
    status: GpuStatus,
    time: f32,
    step: u32,
    limits_over_time: Vec<TimeStepLimits>,
    indirect_nodes: Indirect,
    particle_flags: Vec<ParticleFlags>,
    particle_parameters: Vec<ParticleParameters>,
    particle_positions_and_collider_bits: Vec<PositionAndColliderBits>,
    particle_position_gradients: Vec<Matrix4x3<f32>>,
    particle_velocities: Vec<Vector4<f32>>,
    particle_velocity_gradients: Vec<Matrix4x3<f32>>,

    grid: Option<MappedDownloadsGrid>,
}

struct MappedDownloadsGrid {
    node_ids_and_collider_bits: Vec<NodeIdAndColliderBits>,
    node_momentums: Vec<Vector4<f32>>,
}

fn limits_over_time_len(steps_per_frame: u32) -> usize {
    (steps_per_frame + TIME_STEP_HISTORY_LENGTH) as usize
}

fn limits_over_time_starting_with(
    device: &wgpu::Device,
    time_step_history: &[f32],
    steps_per_frame: u32,
) -> Result<Allocation, Error> {
    let mut limits_over_time =
        vec![TimeStepLimits::default(); limits_over_time_len(steps_per_frame)];
    for (limits, &time_step) in limits_over_time.iter_mut().zip(time_step_history) {
        *limits = TimeStepLimits::from_time_step(time_step);
    }
    Ok(Allocation::new(
        device,
        "limits_over_time",
        &limits_over_time,
    )?)
}

enum PendingUpdateError {
    Input(FrameVerificationError),
    Gpu(Error),
}

impl From<FrameVerificationError> for PendingUpdateError {
    fn from(error: FrameVerificationError) -> Self {
        Self::Input(error)
    }
}

impl From<AllocatorError> for PendingUpdateError {
    fn from(error: AllocatorError) -> Self {
        Self::Gpu(error.into())
    }
}

impl PendingUpdateError {
    fn into_gpu_error(self, frame_input: &FrameInput) -> Error {
        match self {
            Self::Input(error) => frame_input.next_frame_error(error).into(),
            Self::Gpu(error) => error,
        }
    }
}

fn words<T>() -> u32 {
    (size_of::<T>() / size_of::<u32>()) as u32
}

fn word_offset(byte_offset: usize) -> u32 {
    (byte_offset / size_of::<u32>()) as u32
}

macro_rules! parameter {
    ($field:ident) => {
        (
            ParticleBuffer::Parameters,
            WordLayout {
                stride: words::<ParticleParameters>(),
                first: word_offset(std::mem::offset_of!(ParticleParameters, $field)),
                words: 1,
            },
        )
    };
}

const VECTOR_LAYOUT: WordLayout = WordLayout {
    stride: 4,
    first: 0,
    words: 3,
};

struct UpdateSink<'a> {
    device: &'a wgpu::Device,
    offset: usize,
    particle_updates: &'a mut Vec<PendingParticleUpdate>,
    host_updates: &'a mut Vec<HostUpdate>,
}

impl UpdateSink<'_> {
    fn push<T: bytemuck::Pod>(
        &mut self,
        target: (ParticleBuffer, WordLayout),
        values: &[T],
    ) -> Result<(), PendingUpdateError> {
        self.push_masked(target, bytemuck::cast_slice(values), None)
    }

    fn push_host(&mut self, values: HostValues) {
        self.host_updates.push(HostUpdate {
            offset: self.offset,
            values,
        });
    }

    fn push_masked(
        &mut self,
        (buffer, layout): (ParticleBuffer, WordLayout),
        values: &[u32],
        mask: Option<&[u32]>,
    ) -> Result<(), PendingUpdateError> {
        self.particle_updates.push(PendingParticleUpdate {
            buffer,
            layout,
            source: Allocation::new(self.device, "particle_update", values)?,
            mask: mask
                .map(|mask| Allocation::new(self.device, "particle_update_mask", mask))
                .transpose()?,
            offset: self.offset as u32,
        });
        Ok(())
    }
}

fn pending_updates(
    device: &wgpu::Device,
    header: &Header,
    bulk: &OwnedFrameBulk,
    particle_updates: &mut Vec<PendingParticleUpdate>,
    host_updates: &mut Vec<HostUpdate>,
) -> Result<(), PendingUpdateError> {
    let BulkAttribute::Particles(attribute) = bulk.meta.captured_attribute else {
        return Ok(());
    };
    let particle_range = &header
        .get_particle_object(&bulk.meta.object_name)?
        .particle_range;
    if particle_range.is_empty() {
        return Ok(());
    }
    let mut sink = UpdateSink {
        device,
        offset: particle_range.start,
        particle_updates,
        host_updates,
    };
    let inv_scale = 1. / header.consts.simulation_scale;
    pending_particle_updates(&mut sink, inv_scale, attribute, bulk)
}

fn copy_at<T: Copy>(target: &mut [T], offset: usize, values: &[T]) {
    target[offset..offset + values.len()].copy_from_slice(values);
}

fn scaled_vectors(
    bulk: &OwnedFrameBulk,
    inv_scale: f32,
) -> Result<Vec<[f32; 3]>, FrameVerificationError> {
    Ok(bulk
        .assume_floats::<[f32; 3]>()?
        .iter()
        .map(|vector| vector.map(|component| component * inv_scale))
        .collect())
}

fn pending_particle_updates(
    sink: &mut UpdateSink,
    inv_scale: f32,
    attribute: FrameBulkParticles,
    bulk: &OwnedFrameBulk,
) -> Result<(), PendingUpdateError> {
    match attribute {
        FrameBulkParticles::Flags => {
            let (masks, values): (Vec<u32>, Vec<u32>) = bulk
                .assume_ints::<[u32; 2]>()?
                .iter()
                .map(|[mask, values]| (*mask, *values))
                .unzip();
            sink.push_masked(
                (
                    ParticleBuffer::Flags,
                    WordLayout {
                        stride: 1,
                        first: 0,
                        words: 1,
                    },
                ),
                &values,
                Some(&masks),
            )
        }
        FrameBulkParticles::ColliderBits => sink.push(
            (
                ParticleBuffer::PositionsAndColliderBits,
                WordLayout {
                    stride: words::<PositionAndColliderBits>(),
                    first: word_offset(std::mem::offset_of!(
                        PositionAndColliderBits,
                        collider_bits
                    )),
                    words: 1,
                },
            ),
            bulk.assume_ints::<u32>()?,
        ),
        FrameBulkParticles::Transform => {
            let transforms = bulk.assume_floats::<[[f32; 4]; 4]>()?;
            let positions: Vec<[f32; 3]> = transforms
                .iter()
                .map(|[_, _, _, [x, y, z, _]]| [*x, *y, *z].map(|c| c * inv_scale))
                .collect();
            let gradients: Vec<Matrix4x3<f32>> = transforms
                .iter()
                .map(|transform| {
                    let mut gradient = Matrix4::from(*transform)
                        .fixed_view::<4, 3>(0, 0)
                        .into_owned();
                    gradient.row_mut(3).fill(0.);
                    gradient
                })
                .collect();
            sink.push(
                (ParticleBuffer::PositionsAndColliderBits, VECTOR_LAYOUT),
                &positions,
            )?;
            let gradient_words = words::<Matrix4x3<f32>>();
            sink.push(
                (
                    ParticleBuffer::PositionGradients,
                    WordLayout {
                        stride: gradient_words,
                        first: 0,
                        words: gradient_words,
                    },
                ),
                &gradients,
            )
        }
        FrameBulkParticles::Size => {
            let sizes: Vec<f32> = bulk
                .assume_floats::<f32>()?
                .iter()
                .map(|size| size * inv_scale)
                .collect();
            sink.push(parameter!(initial_size), &sizes)
        }
        FrameBulkParticles::Density => sink.push(parameter!(density), bulk.assume_floats::<f32>()?),
        FrameBulkParticles::YoungsModulus => {
            sink.push(parameter!(youngs_modulus), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::PoissonsRatio => {
            sink.push(parameter!(poissons_ratio), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::ViscosityDynamic => {
            sink.push(parameter!(viscosity_dynamic), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::ViscosityBulk => {
            sink.push(parameter!(viscosity_bulk), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::BulkModulus => {
            sink.push(parameter!(bulk_modulus), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::SandAlpha => {
            sink.push(parameter!(sand_alpha), bulk.assume_floats::<f32>()?)
        }
        FrameBulkParticles::Exponent => sink.push(parameter!(exponent), bulk.assume_ints::<i32>()?),
        FrameBulkParticles::Velocity => sink.push(
            (ParticleBuffer::Velocities, VECTOR_LAYOUT),
            &scaled_vectors(bulk, inv_scale)?,
        ),
        FrameBulkParticles::GoalPosition => {
            let goals = scaled_vectors(bulk, inv_scale)?;
            sink.push((ParticleBuffer::Goals, VECTOR_LAYOUT), &goals)?;
            sink.push_host(HostValues::GoalPositions(goals));
            Ok(())
        }
        FrameBulkParticles::GoalStiffness => {
            let stiffnesses = bulk.assume_floats::<f32>()?;
            sink.push(
                (
                    ParticleBuffer::Goals,
                    WordLayout {
                        stride: words::<Goal>(),
                        first: word_offset(std::mem::offset_of!(Goal, stiffness)),
                        words: 1,
                    },
                ),
                stiffnesses,
            )?;
            sink.push_host(HostValues::GoalStiffnesses(stiffnesses.to_vec()));
            Ok(())
        }
        FrameBulkParticles::InitialPosition => {
            sink.push_host(HostValues::InitialPositions(scaled_vectors(
                bulk, inv_scale,
            )?));
            Ok(())
        }
    }
}
