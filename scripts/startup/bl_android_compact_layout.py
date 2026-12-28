# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""
Simple layout for small screens on Android, such as the cover screen of a folding phone.

When the window becomes small the main editor is maximized, when it's large again the full layout
returns. This is the regular "Maximize Area", so the file, the view and the selection stay as they
are. Drawing the interface larger is done by `GHOST_WindowSDL::getDPIHint`.
"""

import sys

import bpy

# Shortest side of the window, in inches at the density of the interface.
# About 5 for the cover screen of a Galaxy Z Fold and 12 for the screen inside.
COMPACT_INCHES = 8.0
POLL_SECONDS = 0.5
# Marks a screen maximized here, to not restore one that the user maximized.
# On the screen, so it still works for a file saved while the phone was folded.
MARK_PROP = "android_compact"

# Window size at the previous check, to only act when the size is stable.
_last_size = (0, 0)
# Workspace that was made compact, so "Back to Previous" isn't immediately undone.
_compact_workspace = ""


def is_compact(width, height, dpi):
    return min(width, height) / dpi < COMPACT_INCHES


def main_area(screen):
    # The 3D view if there is one, the largest editor otherwise.
    return max(
        screen.areas,
        key=lambda area: (area.type == 'VIEW_3D', area.width * area.height),
        default=None,
    )


def update_layout(window, compact):
    """Make the visible layout match the window size, return True when it changed."""
    global _compact_workspace
    screen = window.screen

    if not compact:
        _compact_workspace = ""
        if not (screen.show_fullscreen and screen.get(MARK_PROP)):
            return False
        with bpy.context.temp_override(window=window, screen=screen, area=screen.areas[0]):
            return bpy.ops.screen.back_to_previous() == {'FINISHED'}

    if window.workspace.name == _compact_workspace or screen.show_fullscreen:
        # A screen from a file saved while folded counts as done.
        if screen.get(MARK_PROP):
            _compact_workspace = window.workspace.name
        return False

    area = main_area(screen)
    if area is None:
        return False
    with bpy.context.temp_override(window=window, screen=screen, area=area):
        if bpy.ops.screen.screen_full_area() != {'FINISHED'}:
            return False
    window.screen[MARK_PROP] = True
    _compact_workspace = window.workspace.name
    return True


def poll_window():
    global _last_size
    windows = bpy.context.window_manager.windows
    if not windows:
        return POLL_SECONDS
    window = windows[0]
    size = (window.width, window.height)
    stable = size == _last_size
    _last_size = size
    # The operators would interfere with one that is running, such as moving an object.
    if stable and min(size) > 0 and not window.modal_operators:
        # Without the "Resolution Scale" preference, it doesn't change the size of the screen.
        preferences = bpy.context.preferences
        dpi = preferences.system.dpi / preferences.view.ui_scale
        try:
            update_layout(window, is_compact(*size, dpi))
        except RuntimeError as ex:
            print("Android compact layout: {!s}".format(ex))
    return POLL_SECONDS


def register():
    # CPython's marker for an Android build.
    if not hasattr(sys, "getandroidapilevel"):
        return
    bpy.app.timers.register(poll_window, first_interval=POLL_SECONDS, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(poll_window):
        bpy.app.timers.unregister(poll_window)
