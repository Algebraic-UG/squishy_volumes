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

use rayon::iter::{IntoParallelIterator, ParallelIterator};
use squishy_volumes_file_frame::{IoState, IoStateError, ParticlesObject, Value, two_f32_to_u32};
use squishy_volumes_file_input::{Header, Object, ObjectCollider};
use squishy_volumes_util::{
    AnimatedGlobals, InvalidParticle, ParticleFlags, ParticleParameters, attribute,
    validate_particle,
};
use thiserror::Error;

#[derive(Error, Debug)]
pub enum InvalidState {
    #[error("particle #{particle_index} of '{name}' is invalid")]
    Particle {
        name: String,
        particle_index: usize,
        source: InvalidParticle,
    },

    #[error(
        "friction of triangle #{triangle_index} of collider '{name}' must be finite, \
         but is {friction}"
    )]
    Friction {
        name: String,
        triangle_index: usize,
        friction: f32,
    },

    #[error("gravity must be finite, but is {0:?}")]
    Gravity([f32; 3]),

    #[error("damping must be finite, but is {0}")]
    Damping(f32),

    #[error("failed to read the particles")]
    IoState(#[from] IoStateError),
}

pub fn validate_state(io_state: &IoState, header: &Header) -> Result<(), InvalidState> {
    validate_globals(&io_state.animated_globals)?;
    validate_frictions(&io_state.collider.triangle_frictions, header)?;
    for (name, particles) in &io_state.particle_objects {
        validate_particles(name, particles)?;
    }
    Ok(())
}

fn validate_globals(
    AnimatedGlobals {
        gravity_x,
        gravity_y,
        gravity_z,
        damping,
    }: &AnimatedGlobals,
) -> Result<(), InvalidState> {
    let gravity = [*gravity_x, *gravity_y, *gravity_z];
    if !gravity.iter().all(|component| component.is_finite()) {
        return Err(InvalidState::Gravity(gravity));
    }
    if !damping.is_finite() {
        return Err(InvalidState::Damping(*damping));
    }
    Ok(())
}

fn validate_frictions(triangle_frictions: &[f32], header: &Header) -> Result<(), InvalidState> {
    for (name, object) in &header.objects {
        let Object::Collider(ObjectCollider { triangle_range, .. }) = object else {
            continue;
        };
        let not_finite = triangle_frictions[triangle_range.clone()]
            .iter()
            .enumerate()
            .find(|(_, friction)| !friction.is_finite());
        if let Some((triangle_index, friction)) = not_finite {
            return Err(InvalidState::Friction {
                name: name.clone(),
                triangle_index,
                friction: *friction,
            });
        }
    }
    Ok(())
}

fn validate_particles(name: &str, particles: &ParticlesObject) -> Result<(), InvalidState> {
    fn view<'a, A: attribute::Trait>(
        name: &str,
        particles: &'a ParticlesObject,
    ) -> Result<&'a [A::T], IoStateError>
    where
        A::T: Value,
    {
        particles
            .view_attr::<A>()
            .map_err(|error| error.attach_name(name))
    }

    let flags = view::<attribute::Flags>(name, particles)?;
    let density = view::<attribute::Density>(name, particles)?;
    let initial_size = view::<attribute::InitialSize>(name, particles)?;
    let viscosity_dynamic = view::<attribute::ViscosityDynamic>(name, particles)?;
    let viscosity_bulk = view::<attribute::ViscosityBulk>(name, particles)?;
    let youngs_modulus = view::<attribute::YoungsModulus>(name, particles)?;
    let poissons_ratio = view::<attribute::PoissonsRatio>(name, particles)?;
    let sand_alpha = view::<attribute::SandAlpha>(name, particles)?;
    let volume_gain = view::<attribute::VolumeGain>(name, particles)?;
    let bulk_modulus = view::<attribute::BulkModulus>(name, particles)?;
    let exponent = view::<attribute::Exponent>(name, particles)?;
    let failure_strain = view::<attribute::FailureStrain>(name, particles)?;
    let goal_stiffness = view::<attribute::GoalStiffness>(name, particles)?;

    let first_invalid = (0..particles.num_particles)
        .into_par_iter()
        .find_map_first(|index| {
            let parameters = ParticleParameters {
                density: density[index],
                initial_size: initial_size[index],
                viscosity_dynamic: viscosity_dynamic[index],
                viscosity_bulk: viscosity_bulk[index],
                youngs_modulus: youngs_modulus[index],
                poissons_ratio: poissons_ratio[index],
                sand_alpha: sand_alpha[index],
                volume_gain: volume_gain[index],
                bulk_modulus: bulk_modulus[index],
                exponent: exponent[index] as i32,
                failure_strain: failure_strain[index],
            };
            validate_particle(
                ParticleFlags(two_f32_to_u32(flags[index])),
                &parameters,
                goal_stiffness[index],
            )
            .err()
            .map(|source| (index, source))
        });

    match first_invalid {
        Some((particle_index, source)) => Err(InvalidState::Particle {
            name: name.to_string(),
            particle_index,
            source,
        }),
        None => Ok(()),
    }
}
