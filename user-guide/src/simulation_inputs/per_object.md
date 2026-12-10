# Per Object

There are actually not that many things that are truly per-object inputs. Squishy Volumes allows for most things to be different [per-primitive](./per_primitive.html) (particles or triangles). However, it's often enough to have all the primitives share the same value for an input.

For example, we often want material that has the same stiffness everywhere.

And because of this, Squishy Volumes adds some convenient input generating modifiers (Geometry Nodes) by default.


## Type

There are currently two types of input objects
- Particles
- Colliders

In both cases, only mesh objects are supported.

<outlined-img src="generate_particles.png" alt="Generate Particles input modifier"></outlined-img>
<outlined-img src="generate_collider.png" alt="Generate Collider input modifier"></outlined-img>

TODO

## Sampling

One of the really cool advantages of MPM is that we can turn almost all meshes into particles.

TODO

### Grid Node Size

See also this [related section](./globals.html#grid-node-size).

The grid node size is taken into account for particle sampling.
It is common to sample the particles at some multiple (see [factor](#factor)), so that there are (much) more particles than grid nodes.

We need to spawn the particles close enough so that they act as a coherent material instead of a cloud of separate pieces.

Squishy Volumes keeps the default input generating modifier's 'Grid Node Size' socket in sync with the simulation via [Blender's drivers](https://docs.blender.org/manual/en/5.2/animation/drivers/index.html).

### Factor

TODO

### Random

TODO
