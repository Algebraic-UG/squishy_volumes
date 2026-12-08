# Example Setup

Having found the UI, we can skip a few setup steps by using an example setup.

If you're already curious, these are the automated steps:
- Create a new simulation
- Set the grid node size to 0.2
- Set the simulation scale to 5.0
- Add two simulation inputs:
    - primitive mesh cube as particles
    - primitive mesh plane as collider
- Set the particle's output's modifier's scale to 0.1
- Start baking

This gives us the squishy cube falling onto the plane. 

## Choose Blender Save Location

(Assuming that we're using a relative 'Cache' location)

We need to choose a save location for the .blend file so that Squishy Volumes can understand where the simulation files should go.

Go File -> Save As... and select a location and filename in the browser that pops up.

<img src="save_as.svg" alt="Example Setup">

## Select Example

Click the 'Example Setup' button in the 'Overview' panel:

<img src="example_setup.svg" alt="Example Setup">

There are a bunch of example setups!

We're going with one of the simplest to get started: 'Boing Block'.

It's a good idea to tick 'New Scene' as well and click 'Ok'.

<img src="choose_boing_block.svg" alt="Choose Boing Block">

## Already Simulating!

Once the example setup is completed, we're already simulating!

This is indicated by the moving progress bar and it should look something like this:

<img src="setup_completed.svg" alt="Setup Completed">

Now to view the simulation result, we can just press the hotkey 'space' or click the play button on the bottom.

<img src="play_animation.svg" alt="Play Animation">

Finally, the input object 'Cube.001' is blocking our view of the ouput object 'Cube.001 - Output' and we need to hide it.

You can do this either by selecting it and pressing the hotkey 'h', or by clicking the eye button over in the outliner.

<img src="hide_obstructors.svg" alt="Hide Objects">

## Got Started :)

That's it! 🎉🎉🎉

<outlined-video src="result.mp4"></outlined-video>

Of course, this is only the most basic thing you can do with Squishy Volumes.
But, getting started is usually half the effort in learning something new!

Take your time, scroll through the panels.

You might already have a pretty good guess at what each knob and button does, and if not, do not panic.
We will cover the UI in detail in the next chapters of this book.
