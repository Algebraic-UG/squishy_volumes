# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of the Squishy Volumes extension.
# Copyright (C) 2025-2026  Algebraic UG (haftungsbeschränkt)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.


import bpy

from .. import api
from ..api.inputs import GEOMETRY_NODES_TYPES
from ..properties import (
    INPUT_TYPE_PARTICLES,
    get_input_objects_with_uuid,
    get_simulation_objects,
)
from ..registration import class_registration
from .operator_base import ReportingOperator


class OBJECT_OT_Squishy_Volumes_Restrict_View(ReportingOperator, bpy.types.Operator):
    bl_idname = "object.squishy_volumes_restrict_view"
    bl_label = "Squishy Volumes Restrict View"
    bl_description = """Add an empty cuboid for restricting the view.

The selected object is restricted via a geometry nodes modifier.
This modifier deletes points that are outside of the cuboid.
On a simulation output it comes right after loading the output."""
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    empty_name: bpy.props.StringProperty(
        name="Empty Name",
        description="The name of the empty used to restrict the view.",
    )
    fit_vertices: bpy.props.BoolProperty(
        name="Fit vertices",
        description="Create the empty to just fit the current geometry.",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return (
            context.active_object is not None
            and context.active_object.select_get()
            and context.active_object.type in {"MESH", "POINTCLOUD"}
        )

    def invoke(self, context, _):
        self.empty_name = f"{context.active_object.name} - View"
        return context.window_manager.invoke_props_dialog(self)

    def run(self, context):
        obj = context.active_object
        empty = api.restrict_view(
            obj, name=self.empty_name or None, fit_vertices=self.fit_vertices
        )
        self.report({"INFO"}, f"Restricting view of {obj.name} with {empty.name}")
        return {"FINISHED"}


class OBJECT_OT_Squishy_Volumes_Backface_Culling(ReportingOperator, bpy.types.Operator):
    bl_idname = "object.squishy_volumes_backface_culling"
    bl_label = "Squishy Volumes Backface Culling"
    bl_description = """Hide the back faces of the selected objects.

A geometry nodes modifier sets a material that culls back faces in EEVEE
and makes them transparent in Cycles.
Change the material's color to taste."""
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    shadows: bpy.props.BoolProperty(
        name="Cast Shadows",
        description="Let the objects cast shadows. This sets the object's "
        "shadow ray visibility, which EEVEE and Cycles both use.",
        default=False,
    )
    viewport_culling: bpy.props.BoolProperty(
        name="Viewport Backface Culling",
        description="Also enable backface culling in this viewport's shading, "
        "which hides back faces in Solid mode.",
        default=True,
    )
    render_culling: bpy.props.BoolProperty(
        name="Render Backface Culling",
        description="Also enable backface culling in the scene's Workbench "
        "render settings, which hides back faces in Workbench renders.",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def invoke(self, context, _):
        return context.window_manager.invoke_props_dialog(self)

    def run(self, context):
        for obj in context.selected_objects:
            try:
                api.backface_culling(obj, shadows=self.shadows)
            except api.InvalidInput as error:
                self.report({"WARNING"}, f"Skipping: {error}")
                continue
            self.report({"INFO"}, f"Culling back faces of {obj.name}")
        api.show_backface_culling(
            scene=context.scene if self.render_culling else None,
            space=context.space_data if self.viewport_culling else None,
        )
        return {"FINISHED"}


SKIN_ATTRIBUTES = ("Position Gradient", "Collider Bits")
skin_input_items = []


def particle_inputs() -> list[tuple[bpy.types.Object, bpy.types.Object]]:
    return [
        (sim_obj, input_obj)
        for sim_obj in get_simulation_objects()
        for input_obj in get_input_objects_with_uuid(sim_obj.squishy_volumes.uuid)
        if input_obj.squishy_volumes.input_type == INPUT_TYPE_PARTICLES
    ]


def update_skin_input_items(_operator, _context):
    skin_input_items[:] = [
        (input_obj.name, f"{input_obj.name} in {sim_obj.name}", "")
        for sim_obj, input_obj in particle_inputs()
    ]
    return skin_input_items


def missing_skin_attributes(input_obj: bpy.types.Object) -> list:
    return [
        attribute
        for attribute in input_obj.squishy_volumes.alembic_attributes
        if attribute.name in SKIN_ATTRIBUTES and not attribute.enabled
    ]


class OBJECT_OT_Squishy_Volumes_Add_Skin(ReportingOperator, bpy.types.Operator):
    bl_idname = "object.squishy_volumes_add_skin"
    bl_label = "Squishy Volumes Add Skin"
    bl_description = """Let the active object move with the particles of an input.

This adds two outputs of the input: a sequence and a still of the first frame.
A geometry nodes modifier at the end of the stack then moves every point
with its nearest particle in the still."""
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    input_name: bpy.props.EnumProperty(
        name="Input",
        description="The particle input whose particles move the skin.",
        items=update_skin_input_items,
    )
    enable_attributes: bpy.props.BoolProperty(
        name="Enable Output Attributes",
        description="Write the position gradients and collider bits the skin needs. "
        "This only takes effect after recording and baking again.",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (
            obj is not None
            and obj.type in GEOMETRY_NODES_TYPES
            and obj.is_editable
            and bool(particle_inputs())
        )

    def invoke(self, context, _):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        assert isinstance(self.layout, bpy.types.UILayout)
        self.layout.prop(self, "input_name")
        missing = missing_skin_attributes(bpy.data.objects[self.input_name])
        if missing:
            self.layout.label(
                text=f"The input doesn't write {', '.join(a.name for a in missing)}.",
                icon="ERROR",
            )
            self.layout.prop(self, "enable_attributes")

    def run(self, context):
        obj = context.active_object
        input_obj = bpy.data.objects[self.input_name]
        api.add_skin(obj, input_obj)
        missing = missing_skin_attributes(input_obj)
        if missing and self.enable_attributes:
            for attribute in missing:
                attribute.enabled = True
            self.report(
                {"WARNING"},
                f"Enabled the output attributes of {input_obj.name}, "
                "record and bake again for the skin to stretch and rotate.",
            )
            return {"FINISHED"}
        if missing:
            self.report(
                {"WARNING"},
                f"{input_obj.name} doesn't write "
                f"{', '.join(a.name for a in missing)}, "
                "record and bake again after enabling them.",
            )
            return {"FINISHED"}
        self.report({"INFO"}, f"Skinned {obj.name} with {input_obj.name}")
        return {"FINISHED"}


classes = [
    OBJECT_OT_Squishy_Volumes_Restrict_View,
    OBJECT_OT_Squishy_Volumes_Backface_Culling,
    OBJECT_OT_Squishy_Volumes_Add_Skin,
]


def menu_func_restrict_view(self, _context):
    self.layout.operator(
        OBJECT_OT_Squishy_Volumes_Restrict_View.bl_idname,
        icon="MODIFIER",
    )


def menu_func_backface_culling(self, _context):
    self.layout.operator(
        OBJECT_OT_Squishy_Volumes_Backface_Culling.bl_idname,
        icon="MODIFIER",
    )


def menu_func_add_skin(self, _context):
    self.layout.operator(OBJECT_OT_Squishy_Volumes_Add_Skin.bl_idname, icon="MODIFIER")


menu_funcs = [menu_func_restrict_view, menu_func_backface_culling, menu_func_add_skin]


register_view_utils, unregister_view_utils = class_registration(classes, menu_funcs)
