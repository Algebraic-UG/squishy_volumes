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

TODO

### Simulation Scale

TODO

### Domain

TODO

## Animatables

TODO

### Gravity

TODO

### Goal Stiffness

TODO

### Goal Damping

TODO

### Damping

TODO
