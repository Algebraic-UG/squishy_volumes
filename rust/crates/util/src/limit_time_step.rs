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

use crate::{
    ParticleFlags, ParticleParameters, SINGULAR_VALUE_SEPARATION, Svd, T,
    double_partial_elastic_energy_inviscid_by_invariant_3,
    first_piola_stress_inviscid_svd_in_diagonal_space,
    first_piola_stress_neo_hookean_svd_in_diagonal_space,
    partial_elastic_energy_inviscid_by_invariant_3,
    second_derivative_inviscid_svd_in_diagonal_space,
    second_derivative_neo_hookean_svd_in_diagonal_space,
};
use nalgebra::{Matrix3, Vector3};

/// Factor by which a time step may exceed the previous one.
/// Shrinking is never limited, but growing is, so that a time step limit that suddenly rises,
/// e.g. because a fast or stiff object got removed, doesn't make the time step jump.
pub const TIME_STEP_GROWTH_FACTOR: f32 = 1.02;

pub fn cap_max_time_step(max_time_step: f32, seconds_per_frame: f64) -> f32 {
    // rounding up keeps two steps from falling short of the frame
    max_time_step.min(((seconds_per_frame / 2.) as f32).next_up())
}

/// The largest time step allowed to follow `previous_time_step`, unlimited without one.
pub fn limit_time_step_by_growth(previous_time_step: Option<f32>) -> f32 {
    previous_time_step.map_or(f32::MAX, |previous_time_step| {
        previous_time_step * TIME_STEP_GROWTH_FACTOR
    })
}

pub fn principal_stretches(position_gradient: &Matrix3<T>) -> Vector3<T> {
    Svd::new(position_gradient).stretches
}

/// CFL restriction by the sound speed of the deformed material,
/// see [Sun et al. 2020, "Effective Time Step Restrictions for Explicit MPM Simulation"](https://doi.org/10.1111/cgf.14101), Sec. 4.1.
pub fn limit_time_step_by_speed_of_sound(
    flags: &ParticleFlags,
    parameters: &ParticleParameters,
    principal_stretches: &Vector3<T>,
    grid_node_size: T,
) -> T {
    let s = principal_stretches;

    let j = s.product();

    // we need to use L'Hôpital in this case
    let xy_close = (s.x - s.y).abs() < SINGULAR_VALUE_SEPARATION;
    let yz_close = (s.y - s.z).abs() < SINGULAR_VALUE_SEPARATION;
    let zx_close = (s.z - s.x).abs() < SINGULAR_VALUE_SEPARATION;

    let first: Vector3<T>;
    let second: Matrix3<T>;

    if flags.contains(ParticleFlags::IS_SOLID) {
        first = first_piola_stress_neo_hookean_svd_in_diagonal_space(
            parameters.mu(),
            parameters.lambda(),
            s,
        );
        second = second_derivative_neo_hookean_svd_in_diagonal_space(
            parameters.mu(),
            parameters.lambda(),
            s,
        );
    } else if flags.contains(ParticleFlags::IS_FLUID) {
        first = first_piola_stress_inviscid_svd_in_diagonal_space(
            parameters.bulk_modulus,
            parameters.exponent,
            s,
        );
        second = second_derivative_inviscid_svd_in_diagonal_space(
            parameters.bulk_modulus,
            parameters.exponent,
            s,
        );
    } else {
        unreachable!("validation lets only solid or fluid particles through")
    }

    let kappa = [
        s.x * s.x * second.m11,
        s.y * s.y * second.m22,
        s.z * s.z * second.m33,
        s.x * s.y
            * if xy_close {
                (first.x + s.x * second.m11 - s.y * second.m21) / 2. / s.x
            } else {
                (s.x * first.x - s.y * first.y) / (s.x * s.x - s.y * s.y)
            },
        s.y * s.z
            * if yz_close {
                (first.y + s.y * second.m22 - s.z * second.m32) / 2. / s.y
            } else {
                (s.y * first.y - s.z * first.z) / (s.y * s.y - s.z * s.z)
            },
        s.z * s.x
            * if zx_close {
                (first.z + s.z * second.m33 - s.x * second.m13) / 2. / s.z
            } else {
                (s.z * first.z - s.x * first.x) / (s.z * s.z - s.x * s.x)
            },
    ]
    .into_iter()
    .max_by(T::total_cmp)
    .unwrap()
        / j;
    let has_no_stiffness = kappa <= 0.;
    if has_no_stiffness {
        return T::MAX;
    }
    let current_density = parameters.density / j;

    let c = (kappa / current_density).sqrt();

    grid_node_size / c
}

/// Limits the time step so that a particle alone in its grid neighbourhood stays stable.
///
/// Such a particle's velocity gradient changes per step by `-Δt · 4 / (ρ h²) · τ`,
/// where `4 / h²` is the inverse inertia of quadratic B-splines. In each isotropic mode
/// (shear and volume change), elasticity contributes a stiffness `a` and viscosity a
/// damping `b`, and the explicit update stays stable while `a Δt² + 2 b Δt ≤ 4`.
///
/// At rest this is the single particle restriction of
/// [Bai & Schroeder 2022, "Stability Analysis of Explicit MPM"](https://doi.org/10.1111/cgf.14620),
/// Eq. (4), with `ξ = 4 / h²` and `r = 1`, since the MLS force makes their `R` the identity.
/// Solids take the stiffness at their current stretch, which grows with the largest principal
/// stretch but is never taken below the rest stiffness. Fluids take the stiffness from the
/// single particle restriction of [Sun et al. 2020, "Effective Time Step Restrictions for Explicit MPM Simulation"](https://doi.org/10.1111/cgf.14101), technical document Sec. 3.1.
pub fn limit_time_step_by_isolated_particles(
    flags: &ParticleFlags,
    parameters: &ParticleParameters,
    principal_stretches: &Vector3<T>,
    grid_node_size: T,
) -> T {
    let inverse_inertia = 4. / grid_node_size / grid_node_size;
    let elastic = elastic_mode_stiffness(flags, parameters, principal_stretches, grid_node_size);
    let viscous = if flags.contains(ParticleFlags::USE_VISCOSITY) {
        let per_density = inverse_inertia * principal_stretches.product() / parameters.density;
        ModeCoefficients {
            shear: 2. * parameters.viscosity_dynamic * per_density,
            volume: 3. * parameters.viscosity_bulk * per_density,
        }
    } else {
        ModeCoefficients::default()
    };
    limit_time_step_of_damped_oscillator(elastic.shear, viscous.shear).min(
        limit_time_step_of_damped_oscillator(elastic.volume, viscous.volume),
    )
}

#[derive(Default)]
struct ModeCoefficients {
    shear: T,
    volume: T,
}

fn elastic_mode_stiffness(
    flags: &ParticleFlags,
    parameters: &ParticleParameters,
    principal_stretches: &Vector3<T>,
    grid_node_size: T,
) -> ModeCoefficients {
    if flags.contains(ParticleFlags::IS_SOLID) {
        let per_density = 4. / grid_node_size / grid_node_size / parameters.density;
        let stretched_mu =
            parameters.mu() * largest_squared_stretch_but_at_least_rest(principal_stretches);
        let lambda = parameters.lambda();
        ModeCoefficients {
            shear: 2. * stretched_mu * per_density,
            volume: (2. * stretched_mu + 3. * lambda) * per_density,
        }
    } else if flags.contains(ParticleFlags::IS_FLUID) {
        let time_step =
            limit_time_step_by_isolated_fluid(parameters, principal_stretches, grid_node_size);
        ModeCoefficients {
            shear: 0.,
            volume: 4. / time_step / time_step,
        }
    } else {
        unreachable!("validation lets only solid or fluid particles through")
    }
}

fn largest_squared_stretch_but_at_least_rest(principal_stretches: &Vector3<T>) -> T {
    principal_stretches.abs().max().powi(2).max(1.)
}

// Effective time step restrictions for explicit MPM simulation,
// Technical document "Simple bounds"
fn limit_time_step_by_isolated_fluid(
    parameters: &ParticleParameters,
    principal_stretches: &Vector3<T>,
    grid_node_size: T,
) -> T {
    if parameters.bulk_modulus <= 0. {
        return T::MAX;
    }
    let j = principal_stretches.product();
    const K: T = 6.; // quadratic splines
    const D: T = 3.; // 3D
    let first = partial_elastic_energy_inviscid_by_invariant_3(
        parameters.bulk_modulus,
        parameters.exponent,
        j,
    );
    if (j - 1.).abs() > SINGULAR_VALUE_SEPARATION {
        return grid_node_size / j * (parameters.density * (j - 1.) / (K * first * D)).sqrt();
    }

    let second = double_partial_elastic_energy_inviscid_by_invariant_3(
        parameters.bulk_modulus,
        parameters.exponent,
        j,
    );

    grid_node_size * (parameters.density / (K * second * D)).sqrt()
}

fn limit_time_step_of_damped_oscillator(stiffness: T, damping: T) -> T {
    let stiffness = stiffness.max(0.);
    let damping = damping.max(0.);
    let denominator = damping + (damping * damping + 4. * stiffness).sqrt();
    if denominator <= 0. {
        return T::MAX;
    }
    4. / denominator
}

/// Restriction by particle velocity, similar to [Sun et al. 2020, "Effective Time Step Restrictions for Explicit MPM Simulation"](https://doi.org/10.1111/cgf.14101), Sec. 4.2.
#[inline]
pub fn limit_time_step_by_velocity(velocity: &Vector3<T>, grid_node_size: T) -> T {
    grid_node_size * 0.5 / velocity.norm().max(grid_node_size * 0.5)
}

/// Restriction by collider vertex velocities, the same as [`limit_time_step_by_velocity`] for particles.
pub fn limit_time_step_by_collider_velocities(
    vertex_velocities: impl IntoIterator<Item = Vector3<T>>,
    grid_node_size: T,
) -> Option<T> {
    vertex_velocities
        .into_iter()
        .map(|velocity| limit_time_step_by_velocity(&velocity, grid_node_size))
        .min_by(T::total_cmp)
}

/// Restriction by the change of the deformation gradient, similar to [Sun et al. 2020, "Effective Time Step Restrictions for Explicit MPM Simulation"](https://doi.org/10.1111/cgf.14101), Sec. 4.4.
///
/// No entry may change by more than `δ = 0.2` per step. For fluids, the paper limits the relative
/// volume change `|tr ∇v| Δt` by the same `δ` instead. Here they get both limits.
///
/// The stiffness of a fluid scales like `J^-γ`, so for exponents `γ > 7` the volume change is
/// limited to `7 δ / γ`. This isn't part of the paper: 7 is the largest exponent for which `δ`
/// alone kept the time step from collapsing in our tests.
pub fn limit_time_step_by_deformation(
    flags: &ParticleFlags,
    parameters: &ParticleParameters,
    velocity_gradient: &Matrix3<T>,
) -> T {
    const DELTA: T = 0.2;
    const LARGEST_UNSCALED_EXPONENT: T = 7.;
    let largest_entry_rate = velocity_gradient.abs().max();
    let largest_rate = if flags.contains(ParticleFlags::IS_FLUID) {
        let exponent_scale = (parameters.exponent as T / LARGEST_UNSCALED_EXPONENT).max(1.);
        largest_entry_rate.max(velocity_gradient.trace().abs() * exponent_scale)
    } else {
        largest_entry_rate
    };
    DELTA / largest_rate.max(1e-8)
}
