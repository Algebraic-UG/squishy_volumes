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
    Matrix9, SINGULAR_VALUE_SEPARATION, T, Vector9, ensure_err, safe_inverse::SafeInverse,
};
use nalgebra::{Matrix3, Vector3, stack};
use thiserror::Error;

#[derive(Error, Debug, Clone, Copy)]
pub enum EnergyError {
    #[error("Young's modulus must be finite and at least 0, but is {0}")]
    YoungsModulusOutOfBounds(T),
    #[error("Poisson's ratio must be at least 0 and less than 0.5, but is {0}")]
    PoissonsRatioOutOfBounds(T),
    #[error("exponent must be at least 2, but is {0}")]
    ExponentOutOfBounds(i32),
    #[error("bulk modulus must be finite and at least 0, but is {0}")]
    BulkModulusOutOfBounds(T),

    #[error("the position gradient is not invertible")]
    PositionGradientNotInvertible,
    #[error("the position gradient has a negative determinant")]
    PositionGradientNonPositive,
}

#[inline]
pub fn youngs_modulus_in_bounds(value: T) -> Result<(), EnergyError> {
    if is_finite_and_at_least_zero(value) {
        Ok(())
    } else {
        Err(EnergyError::YoungsModulusOutOfBounds(value))
    }
}

#[inline]
pub(crate) fn is_finite_and_at_least_zero(value: T) -> bool {
    value.is_finite() && value >= 0.
}

#[inline]
pub fn poissons_ratio_in_bounds(value: T) -> Result<(), EnergyError> {
    if (0. ..0.5).contains(&value) {
        Ok(())
    } else {
        Err(EnergyError::PoissonsRatioOutOfBounds(value))
    }
}

/// Lamé reparameterization of `μ`, see [Smith et al. 2018, "Stable Neo-Hookean Flesh Simulation"](https://doi.org/10.1145/3180491), Sec. 3.4.
#[inline]
pub fn mu_stable_neo_hookean(mu: T) -> T {
    4. / 3. * mu
}

/// Lamé reparameterization of `λ`, see [Smith et al. 2018, "Stable Neo-Hookean Flesh Simulation"](https://doi.org/10.1145/3180491), Sec. 3.4.
#[inline]
pub fn lambda_stable_neo_hookean(lambda: T, mu: T) -> T {
    lambda + 5. / 6. * mu
}

/// Second invariant `I₂ = ‖F‖²`, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (B.7).
#[inline]
pub fn invariant_2(position_gradient: &Matrix3<T>) -> T {
    position_gradient.norm_squared()
}

#[inline]
pub fn invariant_2_by_svd(singular_values: &Vector3<T>) -> T {
    singular_values.norm_squared()
}

/// See [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (B.20).
#[inline]
#[allow(clippy::toplevel_ref_arg)]
pub fn partial_invariant_2_by_position_gradient(position_gradient: &Matrix3<T>) -> Matrix3<T> {
    2. * position_gradient
}

#[inline]
pub fn partial_invariant_2_by_svd(singular_values: &Vector3<T>) -> Vector3<T> {
    2. * *singular_values
}

/// Third invariant `I₃ = det F`, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (B.8).
#[inline]
pub fn invariant_3(position_gradient: &Matrix3<T>) -> T {
    position_gradient.determinant()
}

#[inline]
pub fn invariant_3_by_svd(singular_values: &Vector3<T>) -> T {
    singular_values.product()
}

/// See [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (B.23).
#[inline]
#[allow(clippy::toplevel_ref_arg)]
pub fn partial_invariant_3_by_position_gradient(position_gradient: &Matrix3<T>) -> Matrix3<T> {
    let c = |i| position_gradient.column(i);
    stack![
        c(1).cross(&c(2)), c(2).cross(&c(0)), c(0).cross(&c(1));
    ]
}

#[inline]
pub fn partial_invariant_3_by_svd(singular_values: &Vector3<T>) -> Vector3<T> {
    Vector3::new(
        singular_values.y * singular_values.z,
        singular_values.x * singular_values.z,
        singular_values.x * singular_values.y,
    )
}

#[inline]
pub fn double_partial_invariant_3_by_svd(singular_values: &Vector3<T>) -> Matrix3<T> {
    let x = singular_values.x;
    let y = singular_values.y;
    let z = singular_values.z;
    Matrix3::from_column_slice(&[
        0., z, y, //
        z, 0., x, //
        y, x, 0., //
    ])
}

/// See [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (4.24).
#[inline]
#[allow(clippy::toplevel_ref_arg)]
pub fn double_partial_invariant_3_by_position_gradient(
    position_gradient: &Matrix3<T>,
) -> Matrix9<T> {
    let c = |i| position_gradient.column(i);
    stack![
        0, (-c(2)).cross_matrix(), c(1).cross_matrix();
        c(2).cross_matrix(), 0, (-c(0)).cross_matrix();
        (-c(1)).cross_matrix(), c(0).cross_matrix(), 0;
    ]
}

/// [Smith et al. 2018, "Stable Neo-Hookean Flesh Simulation"](https://doi.org/10.1145/3180491), Eq. (14):
/// `μ/2 (I₂ − 3) + λ/2 (J − α)² − μ/2 ln(I₂ + 1)` with `α = 1 + 3μ / (4λ)`,
/// expanded to avoid dividing by `λ` and shifted by a constant to vanish at rest.
/// Its Lamé parameters are [`mu_stable_neo_hookean`] and [`lambda_stable_neo_hookean`].
#[inline]
pub fn elastic_energy_stable_neo_hookean(mu: T, lambda: T, position_gradient: &Matrix3<T>) -> T {
    let invariant_2 = invariant_2(position_gradient);
    let invariant_3 = invariant_3(position_gradient);
    mu / 2. * (invariant_2 - 3.) - 3. / 4. * mu * (invariant_3 - 1.)
        + lambda / 2. * (invariant_3 - 1.).powi(2)
        - mu / 2. * ((invariant_2 + 1.) / 4.).ln()
}

#[inline]
pub fn partial_elastic_energy_stable_neo_hookean_by_invariant_2(mu: T, invariant_2: T) -> T {
    mu / 2. * (1. - 1. / (invariant_2 + 1.))
}

#[inline]
pub fn partial_elastic_energy_stable_neo_hookean_by_invariant_3(
    mu: T,
    lambda: T,
    invariant_3: T,
) -> T {
    lambda * (invariant_3 - 1.) - 3. / 4. * mu
}

#[inline]
pub fn first_piola_stress_stable_neo_hookean(
    mu: T,
    lambda: T,
    position_gradient: &Matrix3<T>,
) -> Matrix3<T> {
    partial_elastic_energy_stable_neo_hookean_by_invariant_2(mu, invariant_2(position_gradient))
        * partial_invariant_2_by_position_gradient(position_gradient)
        + partial_elastic_energy_stable_neo_hookean_by_invariant_3(
            mu,
            lambda,
            invariant_3(position_gradient),
        ) * partial_invariant_3_by_position_gradient(position_gradient)
}

#[inline]
pub fn first_piola_stress_stable_neo_hookean_svd(
    mu: T,
    lambda: T,
    u: &Matrix3<T>,
    s: &Vector3<T>,
    v_t: &Matrix3<T>,
) -> Matrix3<T> {
    u * Matrix3::from_diagonal(
        &(partial_elastic_energy_stable_neo_hookean_by_invariant_2(mu, invariant_2_by_svd(s))
            * partial_invariant_2_by_svd(s)
            + partial_elastic_energy_stable_neo_hookean_by_invariant_3(
                mu,
                lambda,
                invariant_3_by_svd(s),
            ) * partial_invariant_3_by_svd(s)),
    ) * v_t
}

/// Neo-Hookean energy density in terms of `F`, see [Jiang et al. 2016, "The Material Point Method for Simulating Continuum Materials"](https://doi.org/10.1145/2897826.2927348), Eq. (46).
#[inline]
pub fn elastic_energy_neo_hookean_old(mu: T, lambda: T, position_gradient: &Matrix3<T>) -> T {
    mu / 2. * ((position_gradient.transpose() * position_gradient).trace() - 3.)
        - mu * position_gradient.determinant().ln()
        + lambda / 2. * position_gradient.determinant().ln().powi(2)
}

/// Neo-Hookean first Piola-Kirchhoff stress, see [Jiang et al. 2016, "The Material Point Method for Simulating Continuum Materials"](https://doi.org/10.1145/2897826.2927348), Eq. (48).
#[inline]
pub fn first_piola_stress_neo_hookean_old(
    mu: T,
    lambda: T,
    position_gradient: &Matrix3<T>,
) -> Result<Matrix3<T>, EnergyError> {
    let position_gradient_inv = position_gradient
        .safe_inverse()
        .ok_or(EnergyError::PositionGradientNotInvertible)?;
    let position_gradient_inv_t = position_gradient_inv.transpose();
    Ok((position_gradient - position_gradient_inv_t) * mu
        + position_gradient_inv_t * lambda * position_gradient.determinant().ln())
}

/// Neo-Hookean energy density in terms of the invariants, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Sec. 5.5.1.
#[inline]
pub fn elastic_energy_neo_hookean_by_invariants(
    mu: T,
    lambda: T,
    invariant_2: T,
    invariant_3: T,
) -> T {
    assert!(invariant_3 > 0.);
    mu / 2. * (invariant_2 - 3.) - mu * invariant_3.ln() + lambda / 2. * invariant_3.ln().powi(2)
}

/// Neo-Hookean energy density, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Sec. 5.5.1.
#[inline]
pub fn elastic_energy_neo_hookean(mu: T, lambda: T, position_gradient: &Matrix3<T>) -> T {
    elastic_energy_neo_hookean_by_invariants(
        mu,
        lambda,
        invariant_2(position_gradient),
        invariant_3(position_gradient),
    )
}

#[inline]
pub fn try_elastic_energy_neo_hookean(
    mu: T,
    lambda: T,
    position_gradient: &Matrix3<T>,
) -> Result<T, EnergyError> {
    let invariant_3 = invariant_3(position_gradient);
    ensure_err!(invariant_3 > 0., EnergyError::PositionGradientNonPositive);
    Ok(elastic_energy_neo_hookean_by_invariants(
        mu,
        lambda,
        invariant_2(position_gradient),
        invariant_3,
    ))
}

/// See [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (5.51).
#[inline]
pub fn partial_elastic_energy_neo_hookean_by_invariant_2(mu: T) -> T {
    mu / 2.
}

/// See [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (5.53).
#[inline]
pub fn partial_elastic_energy_neo_hookean_by_invariant_3(mu: T, lambda: T, invariant_3: T) -> T {
    (lambda * invariant_3.ln() - mu) / invariant_3
}

/// Derivative of [`partial_elastic_energy_neo_hookean_by_invariant_3`], see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (5.53).
#[inline]
pub fn double_partial_elastic_energy_neo_hookean_by_invariant_3(
    mu: T,
    lambda: T,
    invariant_3: T,
) -> T {
    assert!(invariant_3 > 0.);
    (lambda * (1. - invariant_3.ln()) + mu) / invariant_3.powi(2)
}

/// Neo-Hookean first Piola-Kirchhoff stress, see [Jiang et al. 2016, "The Material Point Method for Simulating Continuum Materials"](https://doi.org/10.1145/2897826.2927348), Eq. (48).
#[inline]
pub fn first_piola_stress_neo_hookean(
    mu: T,
    lambda: T,
    position_gradient: &Matrix3<T>,
) -> Matrix3<T> {
    partial_elastic_energy_neo_hookean_by_invariant_2(mu)
        * partial_invariant_2_by_position_gradient(position_gradient)
        + partial_elastic_energy_neo_hookean_by_invariant_3(
            mu,
            lambda,
            invariant_3(position_gradient),
        ) * partial_invariant_3_by_position_gradient(position_gradient)
}

#[inline]
pub fn first_piola_stress_neo_hookean_svd_in_diagonal_space(
    mu: T,
    lambda: T,
    s: &Vector3<T>,
) -> Vector3<T> {
    partial_elastic_energy_neo_hookean_by_invariant_2(mu) * partial_invariant_2_by_svd(s)
        + partial_elastic_energy_neo_hookean_by_invariant_3(mu, lambda, invariant_3_by_svd(s))
            * partial_invariant_3_by_svd(s)
}

#[inline]
pub fn second_derivative_neo_hookean_svd_in_diagonal_space(
    mu: T,
    lambda: T,
    s: &Vector3<T>,
) -> Matrix3<T> {
    Matrix3::from_diagonal_element(partial_elastic_energy_neo_hookean_by_invariant_2(mu) * 2.)
        + double_partial_elastic_energy_neo_hookean_by_invariant_3(
            mu,
            lambda,
            invariant_3_by_svd(s),
        ) * partial_invariant_3_by_svd(s)
            * partial_invariant_3_by_svd(s).transpose()
        + partial_elastic_energy_neo_hookean_by_invariant_3(mu, lambda, invariant_3_by_svd(s))
            * double_partial_invariant_3_by_svd(s)
}

#[inline]
pub fn first_piola_stress_neo_hookean_svd(
    mu: T,
    lambda: T,
    u: &Matrix3<T>,
    s: &Vector3<T>,
    v_t: &Matrix3<T>,
) -> Matrix3<T> {
    u * Matrix3::from_diagonal(&first_piola_stress_neo_hookean_svd_in_diagonal_space(
        mu, lambda, s,
    )) * v_t
}

/// Neo-Hookean energy Hessian, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Sec. 5.5.1.
#[inline]
pub fn hessian_neo_hookean(mu: T, lambda: T, position_gradient: &Matrix3<T>) -> Matrix9<T> {
    let g = Vector9::from_iterator(
        partial_invariant_3_by_position_gradient(position_gradient)
            .iter()
            .cloned(),
    );
    let invariant_3 = invariant_3(position_gradient);
    mu * Matrix9::identity()
        + double_partial_elastic_energy_neo_hookean_by_invariant_3(mu, lambda, invariant_3)
            * g
            * g.transpose()
        + partial_elastic_energy_neo_hookean_by_invariant_3(mu, lambda, invariant_3)
            * double_partial_invariant_3_by_position_gradient(position_gradient)
}

/// Neo-Hookean energy Hessian from the SVD `F = U Σ Vᵀ`, see [Schroeder 2019, "Practical Course on Computing Derivatives in Code"](https://doi.org/10.1145/3305366.3328073), Sec. 5.1.
#[inline]
pub fn hessian_neo_hookean_svd(
    mu: T,
    lambda: T,
    u: &Matrix3<T>,
    s: &Vector3<T>,
    v_t: &Matrix3<T>,
) -> Matrix9<T> {
    // to map from/to "diagonal space"
    let big_uv = v_t.transpose().kronecker(u);

    // first and second derivatives
    let psi_by_s = first_piola_stress_neo_hookean_svd_in_diagonal_space(mu, lambda, s);
    let double_psi_by_s = second_derivative_neo_hookean_svd_in_diagonal_space(mu, lambda, s);

    // we need to use L'Hôpital in this case
    let xy_close = (s.x - s.y).abs() < SINGULAR_VALUE_SEPARATION;
    let yz_close = (s.y - s.z).abs() < SINGULAR_VALUE_SEPARATION;
    let zx_close = (s.z - s.x).abs() < SINGULAR_VALUE_SEPARATION;

    // intermediates, should all be symmetrical and we don't need xx, yy, zz
    let a_xy = if xy_close {
        double_psi_by_s.m11 - double_psi_by_s.m21
    } else {
        (psi_by_s.x - psi_by_s.y) / (s.x - s.y)
    };
    let a_yz = if yz_close {
        double_psi_by_s.m22 - double_psi_by_s.m32
    } else {
        (psi_by_s.y - psi_by_s.z) / (s.y - s.z)
    };
    let a_zx = if zx_close {
        double_psi_by_s.m33 - double_psi_by_s.m13
    } else {
        (psi_by_s.z - psi_by_s.x) / (s.z - s.x)
    };
    let a_yx = a_xy;
    let a_zy = a_yz;
    let a_xz = a_zx;

    let b_xy = (psi_by_s.x + psi_by_s.y) / (s.x + s.y);
    let b_yz = (psi_by_s.y + psi_by_s.z) / (s.y + s.z);
    let b_zx = (psi_by_s.z + psi_by_s.x) / (s.z + s.x);
    let b_yx = b_xy;
    let b_zy = b_yz;
    let b_xz = b_zx;

    let t_xxxx = double_psi_by_s.m11;
    let t_xxxy = 0.;
    let t_xxxz = 0.;
    let t_xxyx = 0.;
    let t_xxyy = double_psi_by_s.m12;
    let t_xxyz = 0.;
    let t_xxzx = 0.;
    let t_xxzy = 0.;
    let t_xxzz = double_psi_by_s.m13;

    let t_xyxx = 0.;
    let t_xyxy = (a_xy + b_xy) / 2.;
    let t_xyxz = 0.;
    let t_xyyx = (a_xy - b_xy) / 2.;
    let t_xyyy = 0.;
    let t_xyyz = 0.;
    let t_xyzx = 0.;
    let t_xyzy = 0.;
    let t_xyzz = 0.;

    let t_xzxx = 0.;
    let t_xzxy = 0.;
    let t_xzxz = (a_xz + b_xz) / 2.;
    let t_xzyx = 0.;
    let t_xzyy = 0.;
    let t_xzyz = 0.;
    let t_xzzx = (a_xz - b_xz) / 2.;
    let t_xzzy = 0.;
    let t_xzzz = 0.;

    let t_yxxx = 0.;
    let t_yxxy = (a_yx - b_yx) / 2.;
    let t_yxxz = 0.;
    let t_yxyx = (a_yx + b_yx) / 2.;
    let t_yxyy = 0.;
    let t_yxyz = 0.;
    let t_yxzx = 0.;
    let t_yxzy = 0.;
    let t_yxzz = 0.;

    let t_yyxx = double_psi_by_s.m21;
    let t_yyxy = 0.;
    let t_yyxz = 0.;
    let t_yyyx = 0.;
    let t_yyyy = double_psi_by_s.m22;
    let t_yyyz = 0.;
    let t_yyzx = 0.;
    let t_yyzy = 0.;
    let t_yyzz = double_psi_by_s.m23;

    let t_yzxx = 0.;
    let t_yzxy = 0.;
    let t_yzxz = 0.;
    let t_yzyx = 0.;
    let t_yzyy = 0.;
    let t_yzyz = (a_yz + b_yz) / 2.;
    let t_yzzx = 0.;
    let t_yzzy = (a_yz - b_yz) / 2.;
    let t_yzzz = 0.;

    let t_zxxx = 0.;
    let t_zxxy = 0.;
    let t_zxxz = (a_zx - b_zx) / 2.;
    let t_zxyx = 0.;
    let t_zxyy = 0.;
    let t_zxyz = 0.;
    let t_zxzx = (a_zx + b_zx) / 2.;
    let t_zxzy = 0.;
    let t_zxzz = 0.;

    let t_zyxx = 0.;
    let t_zyxy = 0.;
    let t_zyxz = 0.;
    let t_zyyx = 0.;
    let t_zyyy = 0.;
    let t_zyyz = (a_zy - b_zy) / 2.;
    let t_zyzx = 0.;
    let t_zyzy = (a_zy + b_zy) / 2.;
    let t_zyzz = 0.;

    let t_zzxx = double_psi_by_s.m31;
    let t_zzxy = 0.;
    let t_zzxz = 0.;
    let t_zzyx = 0.;
    let t_zzyy = double_psi_by_s.m32;
    let t_zzyz = 0.;
    let t_zzzx = 0.;
    let t_zzzy = 0.;
    let t_zzzz = double_psi_by_s.m33;

    let singular_space_hessian = Matrix9::from_column_slice(&[
        t_xxxx, t_xxxy, t_xxxz, t_xxyx, t_xxyy, t_xxyz, t_xxzx, t_xxzy, t_xxzz, //
        t_xyxx, t_xyxy, t_xyxz, t_xyyx, t_xyyy, t_xyyz, t_xyzx, t_xyzy, t_xyzz, //
        t_xzxx, t_xzxy, t_xzxz, t_xzyx, t_xzyy, t_xzyz, t_xzzx, t_xzzy, t_xzzz, //
        t_yxxx, t_yxxy, t_yxxz, t_yxyx, t_yxyy, t_yxyz, t_yxzx, t_yxzy, t_yxzz, //
        t_yyxx, t_yyxy, t_yyxz, t_yyyx, t_yyyy, t_yyyz, t_yyzx, t_yyzy, t_yyzz, //
        t_yzxx, t_yzxy, t_yzxz, t_yzyx, t_yzyy, t_yzyz, t_yzzx, t_yzzy, t_yzzz, //
        t_zxxx, t_zxxy, t_zxxz, t_zxyx, t_zxyy, t_zxyz, t_zxzx, t_zxzy, t_zxzz, //
        t_zyxx, t_zyxy, t_zyxz, t_zyyx, t_zyyy, t_zyyz, t_zyzx, t_zyzy, t_zyzz, //
        t_zzxx, t_zzxy, t_zzxz, t_zzyx, t_zzyy, t_zzyz, t_zzzx, t_zzzy, t_zzzz, //
    ]);

    big_uv * singular_space_hessian * big_uv.transpose()
}

#[inline]
pub fn bulk_modulus_in_bounds(value: T) -> Result<(), EnergyError> {
    if is_finite_and_at_least_zero(value) {
        Ok(())
    } else {
        Err(EnergyError::BulkModulusOutOfBounds(value))
    }
}

#[inline]
pub fn exponent_in_bounds(value: i32) -> Result<(), EnergyError> {
    if value > 1 {
        Ok(())
    } else {
        Err(EnergyError::ExponentOutOfBounds(value))
    }
}

/// Tait-like energy density of a weakly compressible fluid, similar to
/// [Tampubolon et al. 2017, "Multi-Species Simulation of Porous Sand and Water Mixtures"](https://doi.org/10.1145/3072959.3073651), Eq. (11),
/// and [Becker & Teschner 2007, "Weakly Compressible SPH for Free Surface Flows"](https://doi.org/10.2312/SCA/SCA07/209-218), Eq. (7).
#[inline]
pub fn elastic_energy_inviscid_by_invariant(bulk_modulus: T, exponent: i32, invariant_3: T) -> T {
    bulk_modulus_in_bounds(bulk_modulus).expect("validation keeps the bulk modulus in bounds");
    exponent_in_bounds(exponent).expect("validation keeps the exponent in bounds");
    // https://github.com/Algebraic-UG/squishy_volumes/issues/125
    let at_rest = bulk_modulus * (1. - 1. / (1. - exponent as T));
    bulk_modulus * (invariant_3 - invariant_3.powi(1 - exponent) / (1. - exponent as T)) - at_rest
}

#[inline]
pub fn partial_elastic_energy_inviscid_by_invariant_3(
    bulk_modulus: T,
    exponent: i32,
    invariant_3: T,
) -> T {
    bulk_modulus * (1. - 1. / invariant_3.powi(exponent))
}

#[inline]
pub fn double_partial_elastic_energy_inviscid_by_invariant_3(
    bulk_modulus: T,
    exponent: i32,
    invariant_3: T,
) -> T {
    exponent as T * bulk_modulus / invariant_3.powi(exponent + 1)
}

#[inline]
pub fn elastic_energy_inviscid(
    bulk_modulus: T,
    exponent: i32,
    position_gradient: &Matrix3<T>,
) -> T {
    elastic_energy_inviscid_by_invariant(bulk_modulus, exponent, invariant_3(position_gradient))
}

#[inline]
pub fn try_elastic_energy_inviscid(
    bulk_modulus: T,
    exponent: i32,
    position_gradient: &Matrix3<T>,
) -> Result<T, EnergyError> {
    let invariant_3 = invariant_3(position_gradient);
    ensure_err!(invariant_3 > 0., EnergyError::PositionGradientNonPositive);
    Ok(elastic_energy_inviscid_by_invariant(
        bulk_modulus,
        exponent,
        invariant_3,
    ))
}

#[inline]
pub fn first_piola_stress_inviscid(
    bulk_modulus: T,
    exponent: i32,
    position_gradient: &Matrix3<T>,
) -> Matrix3<T> {
    partial_elastic_energy_inviscid_by_invariant_3(
        bulk_modulus,
        exponent,
        invariant_3(position_gradient),
    ) * partial_invariant_3_by_position_gradient(position_gradient)
}

#[inline]
pub fn first_piola_stress_inviscid_svd(
    bulk_modulus: T,
    exponent: i32,
    u: &Matrix3<T>,
    s: &Vector3<T>,
    v_t: &Matrix3<T>,
) -> Matrix3<T> {
    u * Matrix3::from_diagonal(&first_piola_stress_inviscid_svd_in_diagonal_space(
        bulk_modulus,
        exponent,
        s,
    )) * v_t
}

/// Hessian of the inviscid fluid energy, see [Kim & Eberle 2020, "Dynamic Deformables"](https://doi.org/10.1145/3388769.3407490), Eq. (5.50).
#[inline]
pub fn hessian_inviscid(
    bulk_modulus: T,
    exponent: i32,
    position_gradient: &Matrix3<T>,
) -> Matrix9<T> {
    let g = Vector9::from_iterator(
        partial_invariant_3_by_position_gradient(position_gradient)
            .iter()
            .cloned(),
    );
    let invariant_3 = invariant_3(position_gradient);
    double_partial_elastic_energy_inviscid_by_invariant_3(bulk_modulus, exponent, invariant_3)
        * g
        * g.transpose()
        + partial_elastic_energy_inviscid_by_invariant_3(bulk_modulus, exponent, invariant_3)
            * double_partial_invariant_3_by_position_gradient(position_gradient)
}

#[inline]
pub fn first_piola_stress_inviscid_svd_in_diagonal_space(
    bulk_modulus: T,
    exponent: i32,
    s: &Vector3<T>,
) -> Vector3<T> {
    partial_elastic_energy_inviscid_by_invariant_3(bulk_modulus, exponent, invariant_3_by_svd(s))
        * partial_invariant_3_by_svd(s)
}

#[inline]
pub fn second_derivative_inviscid_svd_in_diagonal_space(
    bulk_modulus: T,
    exponent: i32,
    s: &Vector3<T>,
) -> Matrix3<T> {
    double_partial_elastic_energy_inviscid_by_invariant_3(
        bulk_modulus,
        exponent,
        invariant_3_by_svd(s),
    ) * partial_invariant_3_by_svd(s)
        * partial_invariant_3_by_svd(s).transpose()
        + partial_elastic_energy_inviscid_by_invariant_3(
            bulk_modulus,
            exponent,
            invariant_3_by_svd(s),
        ) * double_partial_invariant_3_by_svd(s)
}

#[inline]
pub fn rate_of_strain(velocity_gradient: &Matrix3<T>) -> Matrix3<T> {
    0.5 * (velocity_gradient + velocity_gradient.transpose())
}

#[inline]
pub fn velocity_divergence(velocity_gradient: &Matrix3<T>) -> T {
    velocity_gradient.trace()
}

/// Cauchy stress of a viscous fluid with dynamic and bulk viscosity,
/// see Landau & Lifshitz, "Fluid Mechanics", second edition, Eq. (15.3).
#[inline]
pub fn cauchy_stress_general_viscosity(
    dynamic_viscosity: T,
    bulk_viscosity: T,
    velocity_gradient: &Matrix3<T>,
) -> Matrix3<T> {
    let d = rate_of_strain(velocity_gradient);
    let divergence = velocity_gradient.trace();

    let deviatoric_d = d - Matrix3::from_diagonal_element(divergence / 3.);

    2. * dynamic_viscosity * deviatoric_d
        + bulk_viscosity * Matrix3::from_diagonal_element(divergence)
}

pub fn test_lame_parameters() -> impl Iterator<Item = [T; 2]> + Clone {
    [[10000., 0.3], [1000000., 0.3], [10000., 0.], [0., 0.4]].into_iter()
}

pub fn test_inviscid_parameters() -> impl Iterator<Item = (T, i32)> + Clone {
    [(100., 2), (1000., 2), (100., 7), (1000., 7)].into_iter()
}

pub fn test_viscosity_parameters() -> impl Iterator<Item = [T; 2]> + Clone {
    (0..8).flat_map(|i| (0..8).map(move |j| [i as T, j as T]))
}
