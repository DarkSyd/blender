# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
Exchange models with other Android apps.

BlenderActivity stores models sent by other apps in an inbox folder, they are imported from here.
The way back is a folder in shared storage, which the other app reads once the user grants it access.
"""

import os
import sys

import bpy
from bpy.types import Operator

INBOX_ENV = "BLENDER_ANDROID_INBOX"
OUTBOX_DIR = "/storage/emulated/0/Documents/Blender Exchange"
POLL_SECONDS = 1.0
# File name of the last import, used as the default name to send back.
SOURCE_PROP = "android_exchange_source"

IMPORTERS = {
    ".stl": lambda path: bpy.ops.wm.stl_import(filepath=path),
    ".obj": lambda path: bpy.ops.wm.obj_import(filepath=path),
    ".ply": lambda path: bpy.ops.wm.ply_import(filepath=path),
    ".glb": lambda path: bpy.ops.import_scene.gltf(filepath=path),
}


def import_inbox(inbox):
    """Import and remove every model in the inbox, returning the number of imported files."""
    count = 0
    for name in sorted(os.listdir(inbox)):
        path = os.path.join(inbox, name)
        importer = IMPORTERS.get(os.path.splitext(name)[1].lower())
        if importer is None or not os.path.isfile(path):
            # Includes files still being written, which have a `.part` suffix.
            continue
        before = set(bpy.data.objects)
        try:
            importer(path)
            for ob in set(bpy.data.objects) - before:
                ob[SOURCE_PROP] = name
            count += 1
        except Exception as ex:
            print("Android exchange: failed to import {!r}: {!s}".format(name, ex))
        finally:
            # Also when failing, otherwise it's attempted forever.
            os.remove(path)
    return count


def poll_inbox():
    inbox = os.environ.get(INBOX_ENV)
    # Importing needs a window, and object mode so the new objects can be selected.
    if inbox and os.path.isdir(inbox) and bpy.context.window_manager.windows and bpy.context.mode == 'OBJECT':
        try:
            import_inbox(inbox)
        except OSError as ex:
            print("Android exchange: {!s}".format(ex))
    return POLL_SECONDS


class WM_OT_android_send_model(Operator):
    """Save the selected objects as STL files in Documents/Blender Exchange, for use in other apps"""
    bl_idname = "wm.android_send_model"
    bl_label = "Send to Other App"

    directory: bpy.props.StringProperty(
        name="Directory",
        default=OUTBOX_DIR,
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and any(ob.type == 'MESH' for ob in context.selected_objects)

    def execute(self, context):
        view_layer = context.view_layer
        selected = list(context.selected_objects)
        active = view_layer.objects.active

        # Objects from the same file go back into one file, using its original name.
        files = {}
        for ob in selected:
            if ob.type == 'MESH':
                source = ob.get(SOURCE_PROP)
                name = os.path.splitext(source)[0] if isinstance(source, str) else ob.name
                # Never leave the directory, the name may come from a downloaded blend-file.
                files.setdefault(name.replace("/", "_"), []).append(ob)

        try:
            os.makedirs(self.directory, exist_ok=True)
            for name, objects in files.items():
                bpy.ops.object.select_all(action='DESELECT')
                for ob in objects:
                    ob.select_set(True)
                path = os.path.join(self.directory, name + ".stl")
                # Renamed when complete, so other apps never read a partial file.
                bpy.ops.wm.stl_export(
                    filepath=path + ".part", check_existing=False, export_selected_objects=True)
                os.replace(path + ".part", path)
        except (OSError, RuntimeError) as ex:
            self.report({'ERROR'}, "Unable to save: {!s}".format(ex))
            return {'CANCELLED'}
        finally:
            for ob in view_layer.objects:
                ob.select_set(ob in selected)
            view_layer.objects.active = active

        self.report({'INFO'}, "Saved {:d} file(s) in {:s}".format(len(files), self.directory))
        return {'FINISHED'}


def draw_export(self, _context):
    self.layout.operator(WM_OT_android_send_model.bl_idname)


def register():
    # CPython's marker for an Android build.
    if not hasattr(sys, "getandroidapilevel"):
        return
    bpy.utils.register_class(WM_OT_android_send_model)
    bpy.types.TOPBAR_MT_file_export.append(draw_export)
    bpy.app.timers.register(poll_inbox, first_interval=POLL_SECONDS, persistent=True)


def unregister():
    # CPython's marker for an Android build.
    if not hasattr(sys, "getandroidapilevel"):
        return
    if bpy.app.timers.is_registered(poll_inbox):
        bpy.app.timers.unregister(poll_inbox)
    bpy.types.TOPBAR_MT_file_export.remove(draw_export)
    bpy.utils.unregister_class(WM_OT_android_send_model)
