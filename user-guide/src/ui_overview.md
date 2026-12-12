# UI Overview

This chapter gives an overview of the different parts of the UI of the Squishy Volumes Add-on.

This chapter is "show don't tell".

Squishy Volumes' UI is split into
- [Panels](#panels)
- [Modifiers](#modifiers) 
- [Preferences](#preferences)
- [Hidden Operators](#hidden-operators)

Starting with the panels.

## Panels

We've [discovered](getting_started/discover_ui.html) the panels in the getting started chapter.
The panels have the essential controls that are needed in every [basic workflow](basic_workflow/index.html).

### Overview

This is the place where we can manage and monitor all of our currently registered simulations.

<outlined-img src="./panel_overview.png" alt="Overview Panel"></outlined-img>

One must be selected for the panels below.

### Input / Output

Here we can see and manage the inputs and control what will be available in the outputs.

<outlined-img src="./panel_input_output.png" alt="Input / Output Panel"></outlined-img>

### Bake Simulation

The final panel is something like the "gas and brake pedal" for the simulation.

<outlined-img src="./panel_bake_simulation.png" alt="Bake Simulation Panel"></outlined-img>

## Modifiers

Most parameters for setting physical behavior are here.

These are vanilla Blender [Object Modifier](https://docs.blender.org/manual/en/5.2/modeling/modifiers/index.html) that Squishy Volumes adds to our objects (if we want).

### Input Modifiers

See also [simulation inputs](simulation_inputs/index.html).

<outlined-img src="./simulation_inputs/generate_particles.png" alt="Generate Particles input modifier"></outlined-img>
<outlined-img src="./simulation_inputs/generate_collider.png" alt="Generate Collider input modifier"></outlined-img>
<outlined-img src="./simulation_inputs/goals.png" alt="Goals input modifier"></outlined-img>

### Output Modifiers

See also [simulation outputs](simulation_outputs/index.html).

<outlined-img src="./simulation_outputs/mesh_sequence_cache.png" alt="Mesh sequence modifier"></outlined-img>
<outlined-img src="./simulation_outputs/particles.png" alt="Particles modifier"></outlined-img>
<outlined-img src="./simulation_outputs/restrict_view.png" alt="Restrict view modifier"></outlined-img>

## Preferences

See also [preferences](preferences.html).

<outlined-img src="./preferences.png" alt="Add-on preferences"></outlined-img>

## Hidden Operators

There are a few operators that are "hidden": they do not appear in the panels.

(I usually access them via F3 aka. [Menu Search](https://docs.blender.org/manual/en/5.2/interface/operators.html#menu-search))

### Object Operators

<outlined-img src="./object_operators.png" alt="Object operators"></outlined-img>

### Render Operators

<outlined-img src="./render_operator.png" alt="Render operator"></outlined-img>

That wraps up the overview. Now let's continue by learning the [basic workflow](basic_workflow/index.html) in Squishy Volumes!
