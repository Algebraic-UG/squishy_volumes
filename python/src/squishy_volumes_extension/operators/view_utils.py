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


classes = [
    OBJECT_OT_Squishy_Volumes_Restrict_View,
    OBJECT_OT_Squishy_Volumes_Backface_Culling,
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


menu_funcs = [menu_func_restrict_view, menu_func_backface_culling]


register_view_utils, unregister_view_utils = class_registration(classes, menu_funcs)
