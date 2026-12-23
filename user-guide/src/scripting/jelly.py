import bpy
from bl_ext.user_default.squishy_volumes_extension import api as sv

sim_obj = sv.add_simulation("Jelly")

bpy.ops.mesh.primitive_cube_add(size=2)
sv.add_input(sim_obj, bpy.context.active_object, sv.PARTICLES)
sv.add_output(bpy.context.active_object)

bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, -2))
sv.add_input(sim_obj, bpy.context.active_object, sv.COLLIDER)

sv.record_input(sim_obj)
sv.bake(sim_obj, bake_frames=10)
sv.wait_until_baked(sim_obj, timeout_sec=600)

bpy.ops.wm.save_mainfile()
