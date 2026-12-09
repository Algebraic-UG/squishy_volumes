# Per Particle

Squishy Volumes allows for a bunch of inputs to be different *on each particle*.

The default input-generating modifier doesn't do that for the most part, though.
For example, the [Young's modulus](#youngs-modulus) is just copied to each particle in the object.

See [Actually Different Per Particle](#actually-different-per-particle) for mixing it up.

## Physical Parameters

Here are the physical parameters you can assign to each particle.

These parameters are not specific to Squishy Volumes!
They provide a standardized way of quantifying and comparing the mechanical behavior of stuff.
The values are typically determined through controlled experiments.

This means you can simply look up the values for the material you're trying to simulate.
Some tweaking may still be necessary, but it should get you into the right ballpark.

### Density

Use the [Density](https://en.wikipedia.org/wiki/Density) to control how "heavy" a solid or fluid particle is.
This one is often relatively easy to get right.

The value needs to be positive.

Here are some examples of 2x2x2 meter blocks with otherwise default parameters.

<outlined-video src="density.mp4"></outlined-video>

| Material         | Density (g/cm³) |
|------------------|----------------:|
| Cork             |       0.12–0.24 |
| Water            |            1.00 |
| Gold             |           19.30 |

In certain scenes, it can be beneficial to "hack" the material behavior by using a "wrong" density. For example, less dense material can look stiffer on it's own!

The drawback is that the material will *interact differently with other materials*.

### Young's Modulus

Use the [Young's modulus](https://en.wikipedia.org/wiki/Young%27s_modulus) to control how "stiff" a solid particle is.
This is arguably the most important value to get right for a solid.

The value must not be negative.

Here are some examples of 2x2x2 meter blocks with otherwise default parameters.

<outlined-video src="youngs_modulus.mp4"></outlined-video>

| Material               | Young's Modulus (MPa) |
|------------------------|----------------------:|
| Human fat              |           0.003–0.024 |
| Muscle (relaxed)       |              0.02–0.1 |
| Human skin             |                0.1–20 |
| Rubber                 |                  1–10 |
| Bone (spongy)          |                20–500 |
| Plastic bottles        |             800–1,500 |
| Wood                   |          8,000–16,000 |
| Bone (compact)         |         18,000–30,000 |

Metals are *much* stiffer still. The range is enormous.
Note that stiff materials can drive the performance *into the ground* and are generally harder to keep stable.

### Poisson's Ratio

Use the [Poisson's ratio](https://en.wikipedia.org/wiki/Poisson%27s_ratio) to control how well a solid particle "conserves volume".

The value needs to be at least 0 and less than 0.5.

Here are some examples of 2x2x2 meter blocks with 4x sampling and otherwise default parameters.

(Higher sampling avoids fracture in the elongation)

<outlined-video src="poissons_ratio.mp4"></outlined-video>

| Material       | Poisson's Ratio |
|----------------|----------------:|
| Cork           |            0.00 |
| Kitchen sponge |            0.30 |
| Rubber         |            0.49 |

## Actually Different Per Particle

It is possible to have an object half-half, soft and stiff, or even solid and fluid.
It's just that you'll need to modify the default or set up your own Geometry Nodes to achieve this.

TODO
