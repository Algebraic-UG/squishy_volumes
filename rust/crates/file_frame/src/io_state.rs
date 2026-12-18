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

use std::collections::BTreeMap;

use squishy_volumes_util::{AnimatedGlobals, attribute};

use super::*;

#[derive(thiserror::Error, Debug)]
pub enum IoStateError {
    #[error("failed to access particle object '{name}'")]
    ParticleObject {
        name: String,
        source: ParticleObjectError,
    },
}

#[derive(thiserror::Error, Debug)]
pub enum ParticleObjectError {
    #[error("the io state doesn't contain this object")]
    Missing,
    #[error("failed to access attribute '{key:?}'")]
    Attribute {
        key: attribute::Key,
        source: AttributeAccessError,
    },
}

impl ParticleObjectError {
    pub fn attach_name(self, name: &str) -> IoStateError {
        IoStateError::ParticleObject {
            name: name.to_string(),
            source: self,
        }
    }
}

#[derive(thiserror::Error, Debug)]
pub enum AttributeAccessError {
    #[error("attribute is missing")]
    Missing,
    #[error("attribute is duplicate")]
    Duplicate,
    #[error("attribute type mismatch")]
    TypeMismatch,
}

/// Lengths are stored in io units, the simulation works in io units divided
/// by the simulation scale.
#[derive(Clone, serde::Serialize, serde::Deserialize, Default)]
pub struct IoState {
    pub time: f64,

    pub animated_globals: AnimatedGlobals,

    pub particle_objects: BTreeMap<String, ParticlesObject>,

    pub collider: Collider,

    /// The latest time step in seconds, it bounds how much the next one can grow.
    #[serde(with = "previous_time_step_as_history")]
    pub previous_time_step: Option<f32>,

    // these can be computed from scratch, so they are optional
    pub bvh: Option<squishy_volumes_mesh_util::BoundingVolumeHierarchy>,
    pub grid_nodes: Option<GridNodes>,
}

impl IoState {
    /// Converts lengths from io units into simulation units.
    pub fn convert_to_simulation_units(&mut self, simulation_scale: f32) {
        self.scale_lengths(1. / simulation_scale);
    }

    /// Converts lengths from simulation units into io units.
    pub fn convert_to_io_units(&mut self, simulation_scale: f32) {
        self.scale_lengths(simulation_scale);
    }

    fn scale_lengths(&mut self, factor: f32) {
        self.particle_objects
            .values_mut()
            .for_each(|particle_object| particle_object.scale_lengths(factor));
        self.collider.scale_lengths(factor);
        if let Some(grid_nodes) = &mut self.grid_nodes {
            grid_nodes.scale_lengths(factor);
        }
    }

    pub fn get_particle_object(&self, name: &str) -> Result<&ParticlesObject, IoStateError> {
        self.particle_objects
            .get(name)
            .ok_or(IoStateError::ParticleObject {
                name: name.to_string(),
                source: ParticleObjectError::Missing,
            })
    }
    pub fn get_particle_object_mut(
        &mut self,
        name: &str,
    ) -> Result<&mut ParticlesObject, IoStateError> {
        self.particle_objects
            .get_mut(name)
            .ok_or(IoStateError::ParticleObject {
                name: name.to_string(),
                source: ParticleObjectError::Missing,
            })
    }

    pub fn collect<A: attribute::Trait>(
        &mut self,
    ) -> Result<impl Iterator<Item = A::T> + use<A>, IoStateError>
    where
        A::T: Value,
    {
        Ok(self
            .particle_objects
            .iter_mut()
            .map(|(name, particle_object)| {
                particle_object
                    .remove_attr::<A>()
                    .map_err(|error| error.attach_name(name))
            })
            .collect::<Result<Vec<_>, _>>()?
            .into_iter()
            .flatten())
    }
}

// Frames used to store a history of time steps, oldest first.
pub(crate) mod previous_time_step_as_history {
    use serde::{Deserialize as _, Deserializer, Serialize as _, Serializer};

    pub fn serialize<S: Serializer>(
        previous_time_step: &Option<f32>,
        serializer: S,
    ) -> Result<S::Ok, S::Error> {
        previous_time_step.as_slice().serialize(serializer)
    }

    pub fn deserialize<'de, D: Deserializer<'de>>(
        deserializer: D,
    ) -> Result<Option<f32>, D::Error> {
        Ok(Vec::<f32>::deserialize(deserializer)?.last().copied())
    }
}
