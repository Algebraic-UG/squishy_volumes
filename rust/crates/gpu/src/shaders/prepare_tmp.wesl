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

import package::util::dispatch::get_global_index;
import package::util::status::PARTICLE_CLOSE_TO_INVERTED;
import package::util::damage::tensile_strain_squared;
import package::util::particle_flags::{
    DAMAGE_IS_PERMANENT,
    DAMAGE_TO_LIQUID,
    FAILED,
    IS_ACTIVE,
    IS_BROKEN,
    IS_FLUID,
    IS_SOLID,
    USE_DAMAGE,
    USE_SAND_ALPHA,
    USE_VISCOSITY,
};
import package::util::particle_parameters::{ParticleParameters, initial_volume, lambda, mass, mu};
import package::util::grid::PositionAndColliderBits;
import package::util::elastic::{first_piola_stress_inviscid, first_piola_stress_neo_hookean};
import package::sand::sand_plasticity;
import package::fluid::fluid_plasticity;
import package::viscosity::cauchy_stress_general_viscosity;

@group(0) @binding(0)
var<storage, read_write> time_step: f32;

@group(0) @binding(1)
var<storage, read_write> flags: array<u32>;

@group(0) @binding(2)
var<storage, read_write> parameters: array<ParticleParameters>;

@group(0) @binding(3)
var<storage, read_write> positions_and_collider_bits: array<PositionAndColliderBits>;

@group(0) @binding(4)
var<storage, read_write> position_gradients: array<mat3x3f>;

@group(0) @binding(5)
var<storage, read_write> velocities: array<vec3f>;

@group(0) @binding(6)
var<storage, read_write> velocity_gradients: array<mat3x3f>;

@group(0) @binding(7)
var<storage, read_write> tmp: array<mat4x4f>;

@group(0) @binding(8)
var<storage, read_write> status: atomic<u32>;

override WORKGROUP_SIZE: u32;
override SHADER_ID: u32;
override GRID_NODE_SIZE: f32;

@compute @workgroup_size(WORKGROUP_SIZE)
fn main(
    @builtin(global_invocation_id) global_invocation_id: vec3<u32>,
    @builtin(num_workgroups) num_workgroups: vec3<u32>,
) {
    if is_error() {
        return;
    }
    let scaling = time_step * 4. / (GRID_NODE_SIZE * GRID_NODE_SIZE);

    let global_index = get_global_index(WORKGROUP_SIZE, num_workgroups, global_invocation_id);
    if global_index == 0 {
        set_shader_id();
    }
    if global_index >= arrayLength(&flags) {
        return;
    }

    var flag = flags[global_index];
    if (flag & IS_ACTIVE) == 0 {
        return;
    }

    let parameter = parameters[global_index];
    let position: vec3f = positions_and_collider_bits[global_index].position;
    var position_gradient = position_gradients[global_index];
    let velocity = velocities[global_index];
    let velocity_gradient = velocity_gradients[global_index];

    if determinant(position_gradient) <= 0. {
        atomicOr(&status, PARTICLE_CLOSE_TO_INVERTED);
        flags[global_index] |= FAILED;
        return;
    }

    var stress = mat3x3f();
    if (flag & IS_SOLID) > 0 {
        if (flag & USE_SAND_ALPHA) > 0 {
            position_gradient = sand_plasticity(
                mu(parameter),
                lambda(parameter),
                parameter.sand_alpha,
                position_gradient,
            );
            position_gradients[global_index] = position_gradient;
        }

        if (flag & USE_DAMAGE) > 0 {
            let stays_broken = (flag & DAMAGE_IS_PERMANENT) > 0 && (flag & IS_BROKEN) > 0;
            let breaks = tensile_strain_squared(parameter.poissons_ratio, position_gradient)
                >= parameter.failure_strain * parameter.failure_strain;
            if stays_broken || breaks {
                flag |= IS_BROKEN;
                if (flag & DAMAGE_TO_LIQUID) > 0 {
                    if (flag & DAMAGE_IS_PERMANENT) > 0 {
                        flag = (flag & ~IS_SOLID) | IS_FLUID;
                    }
                    position_gradient = fluid_plasticity(position_gradient);
                } else {
                    position_gradient = sand_plasticity(
                        mu(parameter),
                        lambda(parameter),
                        parameter.sand_alpha,
                        position_gradient,
                    );
                }
                flags[global_index] = flag;
                position_gradients[global_index] = position_gradient;
            }
        }
    }
    if (flag & IS_SOLID) > 0 {
        stress = first_piola_stress_neo_hookean(mu(parameter), lambda(parameter), position_gradient);
    }
    if (flag & IS_FLUID) > 0 {
        position_gradient = fluid_plasticity(position_gradient);
        position_gradients[global_index] = position_gradient;
        stress = first_piola_stress_inviscid(parameter.bulk_modulus, parameter.exponent, position_gradient);
    }

    var matrix_part = mat3x3f();
    if (flag & USE_VISCOSITY) > 0 {
        let cauchy_stress = cauchy_stress_general_viscosity(
            parameter.viscosity_dynamic,
            parameter.viscosity_bulk,
            velocity_gradient,
        );
        matrix_part = -scaling * determinant(position_gradient) * initial_volume(parameter) * cauchy_stress;
    }

    matrix_part += velocity_gradient * mass(parameter) - stress * transpose(position_gradient) * scaling * initial_volume(parameter);
    let vector_part = velocity * mass(parameter);

    tmp[global_index] = mat4x4f(
        vec4f(matrix_part[0], position.x / GRID_NODE_SIZE),
        vec4f(matrix_part[1], position.y / GRID_NODE_SIZE),
        vec4f(matrix_part[2], position.z / GRID_NODE_SIZE),
        vec4f(vector_part, mass(parameter)),
    );
}

fn is_error() -> bool {
    return (atomicLoad(&status) & 0x0000FFFFu) != 0;
}

fn set_shader_id() {
    atomicAnd(&status, 0x0000FFFFu);
    atomicOr(&status, SHADER_ID << 16);
}
