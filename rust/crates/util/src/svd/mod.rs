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

#[cfg(test)]
mod test;

use nalgebra::{Matrix3, Vector3};

use crate::T;

const MAX_SWEEPS: usize = 8;

/// `F = U Σ Vᵀ` with orthogonal `U` and `V` and positive stretches in no particular order.
#[derive(Clone, Copy, Debug)]
pub struct Svd {
    pub u: Matrix3<T>,
    pub stretches: Vector3<T>,
    pub v_t: Matrix3<T>,
}

impl Svd {
    /// One-sided Jacobi, rotates pairs of columns of `F` until all are perpendicular,
    /// which leaves `U Σ`.
    /// The steps are those in
    /// [van de Geijn and Myers, "Advanced Linear Algebra: Foundations to Frontiers", section 11.3.3](https://www.cs.utexas.edu/~flame/laff/alaff/chapter11-one-sided-Jacobi-method.html),
    /// the method goes back to
    /// [Hestenes 1958, "Inversion of Matrices by Biorthogonalization and Related Results"](https://doi.org/10.1137/0106005).
    /// The stopping criterion relative to the column lengths follows
    /// [Demmel and Veselić 1992, "Jacobi's Method is More Accurate than QR"](https://doi.org/10.1137/0613074).
    ///
    /// Working on `F` instead of `FᵀF` keeps the rounding error near machine precision,
    /// and an undeformed `F` is returned exactly.
    pub fn new(position_gradient: &Matrix3<T>) -> Self {
        let mut scaled_u = *position_gradient;
        let mut v = Matrix3::identity();
        for _ in 0..MAX_SWEEPS {
            let mut is_converged = true;
            for (p, q) in [(0, 1), (0, 2), (1, 2)] {
                if let Some(rotation) = ColumnRotation::making_perpendicular(&scaled_u, p, q) {
                    rotation.apply(&mut scaled_u, p, q);
                    rotation.apply(&mut v, p, q);
                    is_converged = false;
                }
            }
            if is_converged {
                break;
            }
        }

        let stretches = Vector3::from_fn(|i, _| scaled_u.column(i).norm());
        Self {
            u: Matrix3::from_fn(|row, column| scaled_u[(row, column)] / stretches[column]),
            stretches,
            v_t: v.transpose(),
        }
    }

    pub fn rotation(&self) -> Matrix3<T> {
        self.u * self.v_t
    }

    pub fn recompose(&self) -> Matrix3<T> {
        self.u * Matrix3::from_diagonal(&self.stretches) * self.v_t
    }
}

struct ColumnRotation {
    sine: T,
    tangent_of_half_angle: T,
}

impl ColumnRotation {
    fn making_perpendicular(matrix: &Matrix3<T>, p: usize, q: usize) -> Option<Self> {
        let (x, y) = (matrix.column(p), matrix.column(q));
        let product = x.dot(&y);
        if product.abs() <= T::EPSILON * x.norm() * y.norm() {
            return None;
        }
        let cotangent_of_double_angle = (y - x).dot(&(y + x)) / (2. * product);
        let tangent = cotangent_of_double_angle.signum()
            / (cotangent_of_double_angle.abs() + cotangent_of_double_angle.hypot(1.));
        let cosine = 1. / tangent.hypot(1.);
        let sine = cosine * tangent;
        Some(Self {
            sine,
            tangent_of_half_angle: sine / (1. + cosine),
        })
    }

    fn apply(&self, matrix: &mut Matrix3<T>, p: usize, q: usize) {
        let x = matrix.column(p).into_owned();
        let y = matrix.column(q).into_owned();
        matrix.set_column(p, &(x - (y + x * self.tangent_of_half_angle) * self.sine));
        matrix.set_column(q, &(y + (x - y * self.tangent_of_half_angle) * self.sine));
    }
}
