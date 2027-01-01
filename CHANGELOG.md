# [0.4.0] - Unreleased

Simulations now write Alembic files, which Blender plays back with its own cache modifiers.
Particles can break, meshes can follow the particles as a skin, and simulations can be scripted from Python.
Many physics fixes make the results more stable and bring the CPU and GPU closer together.

**Simulations and caches from 0.3.6 or earlier are incompatible with 0.4.0.**
Keep using the original version for those projects or set up the simulations again.
Before reusing a mesh, remove its old Squishy Volumes modifiers.
The Overview panel lists simulations from 0.3.x and can remove them.

## Breaking
- Blender 5.2 or later is required.
- Old inputs and outputs need to be set up again.
- Particle outputs are now Blender point clouds instead of meshes.
- Input attributes are now named `sv_*` instead of `squishy_volumes_*`, and output attributes have no prefix.
- Choose optional output attributes before recording. Only positions are exported by default.
- The separate boolean attributes are replaced by `sv_flags` and `sv_mask`.
- The Generate Particles modifier takes Young's modulus in MPa and density in g/cm³. The attributes stay in SI units.
- Goal Damping is removed, and goal stiffness is set per particle on the goals modifier.
- Collider damping is removed. Collider friction now also dampens bounces.
- Grid output, the Sync toggle and the display start frame are removed.
- Dynamic viscosity no longer resists volume changes, only bulk viscosity does.
- Several operators are removed or have changed arguments. Scripts should use the new Python API.
- Squishy Volumes, including the Rust code, is now licensed under AGPL-3.0-or-later.

## Features
- Output as Alembic files, with several outputs per input, as offset sequences or still frames
- Solid particles can break into sand, once or permanently.
- Skins let a mesh follow the particles. They can tear, or mark where they would.
- Geometry nodes can change any particle attribute during the simulation, not only goals.
- Python API to set up simulations, record inputs, bake and configure rendering
- Two timeline markers per simulation set the recorded frame range.
- Set Up Render in the Render menu, with a preview and a showcase preset
- Eleven new examples, all with camera, light and materials
- Goals can be chosen with an existing mesh.
- Backface culling, and Restrict View can be inverted
- First run setup for the default compute device and cache location
- Release ZIPs can be verified with GitHub artifact attestations.
- The user guide has new chapters on the UI and the simulation inputs.

## Changed
- The particle visualizations now use Alembic data to display points, deformed cubes or a reconstructed surface.
- Release builds append versioned node groups to the .blend file.
- Caches are stored next to the .blend file by default, and their paths can be relative to it.
- New fluids default to a bulk modulus of 10000 and an exponent of 7.
- Both fixed and adaptive time steps are capped at half a frame.
- Adaptive time steps grow by at most 2% per step.
- For fluids, rapid volume changes also shorten the adaptive time step.
- Generate Particles only sets the particle parameters on the first recorded frame.
- Gravity, damping, goal stiffness and collider friction change once per frame instead of being interpolated in between.
- Free disk space is checked before every frame, not only at the start.
- Invalid inputs stop the bake with an error that names the object and the value.
- Input attributes with the wrong type or domain stop the recording with an error that names the object and the attribute.
- Most missing particle attributes fall back to defaults. Active particles still need exactly one material flag, either solid or fluid.
- Many error messages name the affected file, object or frame.
- The input list follows the selection in the viewport.
- The Input and Output panels are merged.
- The version is shown on every panel, and the build info can be copied.
- New simulation empties are part of the scene and can be animated in the Graph Editor. They are hidden in the viewport by default.
- Simulations no longer have a UUID. Please copy them only with Clone, Blender's own Duplicate, Append and Link aren't supported for them.

## Fixed
- Stiff sand and fluids drifted because of an inaccurate SVD.
- Sand gained volume, and pure compression was handled incorrectly.
- Collider friction ignored how hard the impact was.
- Fast colliders, viscosity and strongly stretched solids didn't limit the adaptive time step.
- The GPU time step limit was wrong for fluids.
- Strong damping and stiff goals could destabilize the simulation.
- Colliders with zero-area triangles made particles explode. The default collider modifier removes such triangles now.
- Velocities ignored the simulation scale.
- GPU bakes continued from a stored frame started with outdated velocity gradients.
- Elastic energies were missing from GPU bakes.
- The number of substeps was always shown as zero.
- Crashes left cache locks behind that had to be removed by hand.
- Recording failed if the particle count differed between the current and the first recorded frame.
- Drivers didn't update when the grid node size changed.
- Bakes counted as finished before all frames were stored.
