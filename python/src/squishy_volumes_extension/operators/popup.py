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

from ..bridge import SimulationHandle
from ..errors import ColliderTopologyChanged, InsufficientDiskSpace, ScaledInputError
from ..get_preferences import get_preferences
from ..input_capture import (
    REMOVE_DEGENERATE_TRIANGLES,
    degenerate_triangle_hint,
    remove_degenerate_triangles_toggles,
)
from ..properties import get_simulation_objects
from ..registration import class_registration

FIXING_PREFERENCES = {
    ScaledInputError: "allow_scaled_input",
    InsufficientDiskSpace: "sanity_check_allowed_disk_space",
}

DISABLING_LABELS = {
    "sanity_check_allowed_disk_space": "Disable Disk Space Check",
}


def fixing_preference(errors: list[RuntimeError]) -> str:
    return next(
        (
            preference
            for error in errors
            for error_class, preference in FIXING_PREFERENCES.items()
            if isinstance(error, error_class)
        ),
        "",
    )


def degenerate_triangle_collider(error: RuntimeError) -> str:
    if isinstance(error, ColliderTopologyChanged):
        return error.removing_degenerate_triangles or ""
    return ""


def draw_degenerate_triangle_fix(layout: bpy.types.UILayout, collider_name: str):
    collider = bpy.data.objects.get(collider_name)
    if collider is None:
        return
    for line in degenerate_triangle_hint(collider_name).splitlines():
        layout.label(text=line)
    for toggle in remove_degenerate_triangles_toggles(collider):
        layout.prop(toggle, "value", text=REMOVE_DEGENERATE_TRIANGLES)


def popup_title(session_uid: int) -> str:
    for sim_obj in get_simulation_objects():
        if sim_obj.session_uid == session_uid:
            return f"Squishy Volumes: {sim_obj.name}"
    return "Squishy Volumes"


class SCENE_OT_Squishy_Volumes_Popup(bpy.types.Operator):
    bl_idname = "scene.squishy_volumes_popup"
    bl_label = "Squishy Volumes Message"

    session_uid: bpy.props.IntProperty()
    message: bpy.props.StringProperty()
    fixing_preference: bpy.props.StringProperty(options={"SKIP_SAVE"})
    degenerate_triangle_collider: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        sim = SimulationHandle.get(session_uid=self.session_uid)
        if sim is None:
            return {"FINISHED"}

        self.report(
            {"INFO"},
            message=f"Squishy Volumes clearing last message:\n{sim.last_error or ''}",
        )
        sim.last_error = None
        sim.clear_errors()
        return {"FINISHED"}

    def invoke(self, context, event):
        title = popup_title(self.session_uid)
        if SimulationHandle.exists(session_uid=self.session_uid):
            return context.window_manager.invoke_props_dialog(
                self,
                title=title,
                confirm_text="Clear Message",
            )
        return context.window_manager.invoke_props_dialog(self, title=title, width=600)

    def draw(self, context):
        assert self.layout is not None
        for line in self.message.splitlines():
            self.layout.label(text=line)
        if self.degenerate_triangle_collider:
            self.layout.separator()
            draw_degenerate_triangle_fix(self.layout, self.degenerate_triangle_collider)
        if self.fixing_preference:
            self.layout.separator()
            disabling_label = DISABLING_LABELS.get(self.fixing_preference)
            if disabling_label is None:
                self.layout.prop(get_preferences(), self.fixing_preference)
            else:
                self.layout.prop(
                    get_preferences(),
                    self.fixing_preference,
                    text=disabling_label,
                    invert_checkbox=True,
                )


classes = [
    SCENE_OT_Squishy_Volumes_Popup,
]


register_popup, unregister_popup = class_registration(classes)


def popup(
    session_uid: int,
    message: str,
    fixing_preference: str = "",
    degenerate_triangle_collider: str = "",
):
    if bpy.app.background or not bpy.context.window:
        return
    bpy.ops.scene.squishy_volumes_popup(
        "INVOKE_DEFAULT",
        session_uid=session_uid,
        message=message,
        fixing_preference=fixing_preference,
        degenerate_triangle_collider=degenerate_triangle_collider,
    )


def show_message(session_uid: int, message: str, fixing_preference: str = ""):
    sim = SimulationHandle.get(session_uid=session_uid)
    if sim is not None:
        message = f"""{message}
(Please 'Clear Message' to print to 'Info')"""
        if sim.last_error == message:
            return
        sim.last_error = message
    popup(session_uid, message, fixing_preference)
