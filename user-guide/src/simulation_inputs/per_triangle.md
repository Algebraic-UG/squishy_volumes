# Per Triangle

Currently Squishy Volumes only allows for friction *on each triangle*.

The default input-generating modifier doesn't do that, but you can roll your own Geometry Nodes for this.

## Friction

Use the [friction](https://en.wikipedia.org/wiki/Friction) of a collider to control how much stuff "slides" on it.
It also damps how much stuff bounces off the collider.

The value needs to be between 0 and 1.

Here are some examples of 2x2x1 meter slabs being thrown at an inclined plane with varying friction.

<outlined-video src="friction.mp4"></outlined-video>

| Material Pair             |   Friction |
|---------------------------|-----------:|
| Steel on ice              |       0.02 |
| Wood on wood              |       0.30 |
| Rubber on dry concrete    |  0.70–0.80 |

Note that this value *should* depend on both materials; Squishy Volumes simplifies this.
We just set the collider's value.
