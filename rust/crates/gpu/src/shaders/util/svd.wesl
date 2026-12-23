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

struct Svd {
    U: mat3x3f,
    S: vec3f,
    Vt: mat3x3f,
}

struct ColumnRotation {
    sine: f32,
    tangent_of_half_angle: f32,
}

const MAX_SWEEPS: u32 = 8;
const EPSILON: f32 = 1.1920929e-7;

fn svd(matrix: mat3x3f) -> Svd {
    var u_x = matrix[0];
    var u_y = matrix[1];
    var u_z = matrix[2];
    var v_x = vec3f(1., 0., 0.);
    var v_y = vec3f(0., 1., 0.);
    var v_z = vec3f(0., 0., 1.);

    for (var sweep = 0u; sweep < MAX_SWEEPS; sweep++) {
        let xy = rotation_making_perpendicular(u_x, u_y);
        rotate_columns(xy, &u_x, &u_y);
        rotate_columns(xy, &v_x, &v_y);
        let xz = rotation_making_perpendicular(u_x, u_z);
        rotate_columns(xz, &u_x, &u_z);
        rotate_columns(xz, &v_x, &v_z);
        let yz = rotation_making_perpendicular(u_y, u_z);
        rotate_columns(yz, &u_y, &u_z);
        rotate_columns(yz, &v_y, &v_z);
        if xy.sine == 0. && xz.sine == 0. && yz.sine == 0. {
            break;
        }
    }

    let stretches = vec3f(length(u_x), length(u_y), length(u_z));
    return Svd(
        mat3x3f(u_x / stretches.x, u_y / stretches.y, u_z / stretches.z),
        stretches,
        transpose(mat3x3f(v_x, v_y, v_z)),
    );
}

fn recompose(svd: Svd) -> mat3x3f {
    return mat3x3f(svd.U[0] * svd.S.x, svd.U[1] * svd.S.y, svd.U[2] * svd.S.z) * svd.Vt;
}

fn rotation_making_perpendicular(x: vec3f, y: vec3f) -> ColumnRotation {
    let product = dot(x, y);
    if abs(product) <= EPSILON * length(x) * length(y) {
        return ColumnRotation(0., 0.);
    }
    let cotangent_of_double_angle = dot(y - x, y + x) / (2. * product);
    let tangent = select(-1., 1., cotangent_of_double_angle >= 0.)
        / (abs(cotangent_of_double_angle) + length(vec2f(cotangent_of_double_angle, 1.)));
    let cosine = 1. / length(vec2f(tangent, 1.));
    let sine = cosine * tangent;
    return ColumnRotation(sine, sine / (1. + cosine));
}

fn rotate_columns(rotation: ColumnRotation, x: ptr<function, vec3f>, y: ptr<function, vec3f>) {
    let previous_x = *x;
    let previous_y = *y;
    *x = previous_x - (previous_y + previous_x * rotation.tangent_of_half_angle) * rotation.sine;
    *y = previous_y + (previous_x - previous_y * rotation.tangent_of_half_angle) * rotation.sine;
}
