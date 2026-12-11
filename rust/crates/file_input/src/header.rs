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

use std::collections::BTreeSet;

use squishy_volumes_util::attribute;

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct InputConsts {
    grid_node_size: f32,
    leaf_size: f32,
    pub leaf_threshold: u32,
    pub simulation_scale: f32,
    pub frames_per_second: u32,
    domain_min: [f32; 3],
    domain_max: [f32; 3],
    pub capture_start_frame: i32,
}

#[cfg(any(test, feature = "test-utils"))]
impl InputConsts {
    pub fn test_input() -> Self {
        Self {
            leaf_size: 1.,
            leaf_threshold: 16,
            grid_node_size: 0.5,
            simulation_scale: 1.,
            frames_per_second: 24,
            domain_min: [-100.; 3],
            domain_max: [100.; 3],
            capture_start_frame: 1,
        }
    }
}

impl InputConsts {
    pub fn scaled_grid_node_size(&self) -> f32 {
        self.grid_node_size / self.simulation_scale
    }

    pub fn scaled_leaf_size(&self) -> f32 {
        self.leaf_size / self.simulation_scale
    }

    pub fn unscaled_grid_node_size(&self) -> f32 {
        self.grid_node_size
    }

    pub fn scaled_domain_min(&self) -> [f32; 3] {
        [
            self.domain_min[0] / self.simulation_scale,
            self.domain_min[1] / self.simulation_scale,
            self.domain_min[2] / self.simulation_scale,
        ]
    }
    pub fn unscaled_domain_min(&self) -> [f32; 3] {
        self.domain_min
    }

    pub fn scaled_domain_max(&self) -> [f32; 3] {
        [
            self.domain_max[0] / self.simulation_scale,
            self.domain_max[1] / self.simulation_scale,
            self.domain_max[2] / self.simulation_scale,
        ]
    }
    pub fn unscaled_domain_max(&self) -> [f32; 3] {
        self.domain_max
    }

    pub fn accept_distance(&self) -> f32 {
        self.scaled_grid_node_size() * 2.
    }

    pub fn forget_distance(&self) -> f32 {
        self.scaled_grid_node_size() * 2.2
    }

    pub fn seconds_per_frame(&self) -> f64 {
        1. / self.frames_per_second as f64
    }
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub enum InputObject {
    Particles(InputObjectParticles),
    Collider(InputObjectCollider),
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct InputObjectParticles {
    pub num_particles: u32,
    pub alembic_attributes: BTreeSet<attribute::Key>,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct InputObjectCollider {
    pub collider_id: u32,
    pub num_vertices: u32,
    pub num_triangles: u32,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct InputHeader {
    pub consts: InputConsts,
    pub objects: std::collections::BTreeMap<String, InputObject>,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct Header {
    pub consts: InputConsts,
    pub total_particles: usize,
    pub total_vertices: usize,
    pub total_triangles: usize,
    pub objects: std::collections::BTreeMap<String, Object>,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub enum Object {
    Particles(ObjectParticles),
    Collider(ObjectCollider),
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq)]
pub struct ObjectParticles {
    pub particle_range: std::ops::Range<usize>,
    pub alembic_attributes: BTreeSet<attribute::Key>,
}

#[derive(Clone, Debug, serde::Serialize, serde::Deserialize, PartialEq, Eq)]
pub struct ObjectCollider {
    pub collider_id: u32,
    pub vertex_range: std::ops::Range<usize>,
    pub triangle_range: std::ops::Range<usize>,
}

impl Header {
    pub fn new(InputHeader { consts, objects }: InputHeader) -> Self {
        let mut total_particles = 0;
        let mut total_vertices = 0;
        let mut total_triangles = 0;
        let objects = objects
            .into_iter()
            .map(|(name, object)| {
                (
                    name,
                    match object {
                        InputObject::Particles(InputObjectParticles {
                            num_particles,
                            alembic_attributes,
                        }) => {
                            let num_particles = num_particles as usize;
                            total_particles += num_particles;
                            Object::Particles(ObjectParticles {
                                particle_range: total_particles - num_particles..total_particles,
                                alembic_attributes,
                            })
                        }
                        InputObject::Collider(InputObjectCollider {
                            collider_id,
                            num_vertices,
                            num_triangles,
                        }) => {
                            let num_vertices = num_vertices as usize;
                            let num_triangles = num_triangles as usize;
                            total_vertices += num_vertices;
                            total_triangles += num_triangles;
                            Object::Collider(ObjectCollider {
                                collider_id,
                                vertex_range: total_vertices - num_vertices..total_vertices,
                                triangle_range: total_triangles - num_triangles..total_triangles,
                            })
                        }
                    },
                )
            })
            .collect();
        Self {
            consts,
            total_particles,
            total_vertices,
            total_triangles,
            objects,
        }
    }

    pub fn get_particle_object(
        &self,
        name: &str,
    ) -> Result<&ObjectParticles, crate::FrameVerificationError> {
        if let Object::Particles(object) = self
            .objects
            .get(name)
            .ok_or(crate::ObjectError::NotInHeader.attach_name(name.to_string()))?
        {
            Ok(object)
        } else {
            Err(crate::ObjectError::ChangedType.attach_name(name.to_string()))
        }
    }

    pub fn get_collider_object(
        &self,
        name: &str,
    ) -> Result<&ObjectCollider, crate::FrameVerificationError> {
        if let Object::Collider(object) = self
            .objects
            .get(name)
            .ok_or(crate::ObjectError::NotInHeader.attach_name(name.to_string()))?
        {
            Ok(object)
        } else {
            Err(crate::ObjectError::ChangedType.attach_name(name.to_string()))
        }
    }
}
