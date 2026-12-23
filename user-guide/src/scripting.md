# Scripting

Simulations can also be set up and baked from Python.
This works in Blender's Python console and Text Editor as well as headless with `blender -b`.

## Import

While Squishy Volumes is enabled, its scripting API can be imported from the extension.
If you installed it into a repository other than 'User Default', replace `user_default` with that repository's module name:

```python
from bl_ext.user_default.squishy_volumes_extension import api as sv
```

`sv.__all__` lists everything the API offers, and `help(sv.add_input)` shows the parameters of a single function.
Problems are reported by raising a subclass of `sv.SquishyVolumesError`.

## Minimal Script

This script recreates a squishy cube (similar to the [Example Setup](getting_started/example_setup.md)), records the input and bakes ten frames:

```python
{{#include scripting/jelly.py}}
```

The default cache location is relative to the `.blend` file, so save the file before running the script,
or pass an absolute `directory` to `sv.add_simulation`.
To run it without the UI:

```sh
blender -b jelly.blend --python jelly.py
```

Without `wait_until_baked`, the bake keeps running in the background, just like when started from the panels.

## More Examples

The [example setups](https://github.com/Algebraic-UG/squishy_volumes/tree/main/python/src/squishy_volumes_extension/example) behind the 'Example Setup' button are written with the same API.
They also show how to change simulation settings and the output visualization.

Some of the code there is also concerned with setting up rendering for test purposes and for some of the example videos in this user guide!
