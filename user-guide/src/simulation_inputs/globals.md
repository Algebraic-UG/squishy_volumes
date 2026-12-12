# Globals

Global inputs are parameters that are the same across all objects and particles.
Some are even constant for the entire duration of the simulation.

We set (almost) all the global inputs in the Squishy Volumes 'Input / Output' panel.

<outlined-img src="globals.png" alt="Global inputs in the Input / Output panel"></outlined-img>

## Constants

The constants are set up for each run of a simulation and stay, well, constant.
All of them can be set in the 'Input / Output' panel, except for the 'Domain'.

### Grid Node Size

This is the main resolution knob of a simulation!
The background grid allows for interactions between the particles to happen.
If we want to resolve interactions on a smaller scale, we need smaller nodes.

The value needs to be positive.

We need to min-max between fidelity and performance, see also this [related section](../performance/index.html#grid-node-size).

Because the particle-grid-particle interaction is "fuzzy", the grid node size can radically change collision behavior as seen below.

<outlined-video src="grid_node_size.mp4"></outlined-video>

The input meshes are the same for each run, the particle count differs because the default input generation's sampling takes the grid node size into account. See also this [related section](./per_object.html#grid-node-size).

#### Excessive Jiggling

As we're decreasing the grid node size, it's common to see more high frequency, or "jiggly" movement.
This is expected!
In a sense, this movement "was there before" but the simulation couldn't represent it at the lower resolution, or in other words: Larger grid nodes act like a low-pass filter.
A blunt but effective counter is to introduce some [damping](#damping).

### Frames Per Second

This one might be a bit counter-intuitive, but it can be used to get some cool effects!

The value needs to be a positive integer.

The 'Frames per Second' sets how many Blender frames are in a Squishy Volumes simulation second,
while Blender's own FPS determines how many frames of animation go into a second of rendered video.

If both agree, everything behaves "normally". But if Squishy Volumes' FPS is lower, we get a speed-up effect and vice versa.
Let's have a look at some examples (Blender's FPS is fixed at 24).

<outlined-video src="frames_per_second.mp4"></outlined-video>

Note that at a lower FPS, input animations take longer in simulation time; at a higher FPS, shorter.
The icosphere is seen like a cannonball by the simulation at 10x the FPS.

### Simulation Scale

Another parameter that takes some getting used to.
The simulation scale allows us to simulate the scene as if it were bigger or smaller.

The value needs to be positive.

For physics it matters a lot how big something is.
Big things generally move slower and seem softer and the opposite is true for smaller things.
We can either get the scale right from the get-go or we can fix it afterwards by using this parameter.

Here we can see some examples where we achieve the same scaling effect either by modelling the input geometry so that it's 4, 2, and 1 meters to begin with (Geometry), or by changing the simulation scale to the same effect (Parameter).
The material is the same!

<outlined-video src="simulation_scale.mp4"></outlined-video>

Note that we're not just moving the camera further away in the upper row, the block is big on the left and small on the right.

### Domain

TODO

## Animatables

There are also some globals that can be animated!

> [!IMPORTANT]
> *Animated* inputs must be within the *recording range*, see [recording](../simulation_baking/index.html#recording).

### Gravity

[Gravity](https://en.wikipedia.org/wiki/Gravity) is simplified to act the same on all particles.
By animating it we can add an interesting twist to our scene!

<outlined-video src="gravity.mp4"></outlined-video>

Here we just flipped the direction half-way through the scene.

### Goal Stiffness

TODO

### Damping

[Damping](https://en.wikipedia.org/wiki/Damping) is a blunt but effective way of "calming things down".

The value has to be postive.

Squishy Volumes already does a good amount of "numerical damping" on it's own, but that becomes less as the grid node size is descreasing.
It's sometimes a good idea to add some artifical damping back in.

Another very good use case is to have a material reach *equilibrium* quickly, which can be a pre-cursor to the actual scene we want.
Meaning, we can start the scene with high damping and then cut it to zero once everything is settled.

Here we see a cube that's spawned in twice elongated.
With increasing damping values we see how it's less and less "jiggly".

<outlined-video src="damping.mp4"></outlined-video>

This wraps up the last global input, we continue with the [per-object inputs](./per_object.html).
