# Performance

This chapter is about understanding and improving the performance of Squishy Volumes simulations.

## Grid Node Size

See also this [related section](../simulation_inputs/globals.html#grid-node-size).

This is the main resolution control for the simulation and it has a huge impact on the performance. Smaller nodes mean *more nodes* and we also need to take *more steps* through time.

Assume we need 1 hour to bake at 0.1 grid node size.
Then, leaving everything else the same but decreasing to 0.05 grid node size, we can expect to wait at least *16 hours* 💀 (double the nodes in X, Y, and Z, and double the time steps = 16x).

This is not a shortcoming of Squishy Volumes; this is true for all MPM implementations.

It's imperative to work with larger values for the grid node size while sketching out the scene you have in mind and only go for the smallest value for the final rendering.
This is a real skill to acquire because all scenes *need* at least some level of detail to make sense at all.
