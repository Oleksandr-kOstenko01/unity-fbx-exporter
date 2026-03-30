bl_info = {
    "name": "Unity FBX",
    "author": "Olexander Kostenko",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "File > Export",
    "description": "Export FBX optimized for Unity with axis correction and scene-safe export workflow",
    "category": "Import-Export",
}

import bpy
import mathutils
import math
import os
import tempfile
from bpy_extras.io_utils import ExportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator

# Helper class for state/logging
class ExportState:

    def __init__(self):
        self.shared_data: dict = {}
        self.hidden_collections: list = []
        self.hidden_objects: list = []
        self.disabled_collections: list = []
        self.disabled_objects: list = []
        self.log: list = []

    def add_log(self, message: str, color_code: str = "32"):
        print(f"\033[1;{color_code}m[Unity FBX]\033[0m {message}")
        self.log.append(message)

# Visibility functions
def _unhide_collections(state: ExportState, col):
    if col.exclude:
        return
    for item in col.children:
        if item.exclude:
            continue
        if item.hide_viewport:
            item.hide_viewport = False
            state.hidden_collections.append(item)
        if hasattr(item, "collection") and item.collection.hide_viewport:
            item.collection.hide_viewport = False
            state.disabled_collections.append(item)
        _unhide_collections(state, item)

def _unhide_objects(state: ExportState):
    allowed_types = {'MESH', 'EMPTY', 'ARMATURE'}
    view_layer_names = {ob.name for ob in bpy.context.view_layer.objects}
    for ob in bpy.data.objects:
        if ob.name not in view_layer_names:
            continue
        if ob.type not in allowed_types:
            continue
        if ob.hide_get():
            state.hidden_objects.append(ob)
            ob.hide_set(False)
        if ob.hide_viewport:
            state.disabled_objects.append(ob)
            ob.hide_viewport = False

# Mesh data functions
def _make_single_user_data(state: ExportState):
    copied_count = 0
    seen_meshes = set()
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or ob.data is None:
            continue
        mesh = ob.data
        if id(mesh) in seen_meshes:
            continue
        seen_meshes.add(id(mesh))

        users = [u for u in bpy.data.objects if u.type == 'MESH' and u.data == mesh]
        if len(users) <= 1:
            continue

        active_mods = sum(
            len([m for m in u.modifiers if m.show_viewport])
            for u in users
        )
        if active_mods == 0:
            state.shared_data[ob.name] = mesh

        for u in users:
            u.data = mesh.copy()
            copied_count += 1

    state.add_log(f"Copied {copied_count} meshes to single-user", "34")

def _apply_object_modifiers(state: ExportState):
    bpy.ops.object.select_all(action='DESELECT')
    view_layer_names = {ob.name for ob in bpy.context.view_layer.objects}
    skipped = []
    for ob in bpy.data.objects:
        if ob.name not in view_layer_names:
            continue
        if any(m.type == 'ARMATURE' for m in ob.modifiers):
            skipped.append(ob.name)
            continue
        ob.select_set(True)
    if skipped:
        state.add_log(f"Skipped armature-modifiers: {skipped}", "33")
    if bpy.ops.object.convert.poll():
        state.add_log(f"Converting to meshes: {[o.name for o in bpy.context.selected_objects]}", "36")
        bpy.ops.object.convert(target='MESH')

# Blender → Unity axis fix
def _reset_parent_inverse(ob):
    if ob.parent:
        mat_world = ob.matrix_world.copy()
        ob.matrix_parent_inverse.identity()
        ob.matrix_basis = ob.parent.matrix_world.inverted() @ mat_world

def _apply_rotation(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

def _fix_object(ob, visited: set = None):
    if visited is None:
        visited = set()
    if ob.name in visited:
        print(f"[Unity FBX] Cycle detected at object: {ob.name}, skipping.")
        return
    visited.add(ob.name)

    try:
        if ob.name in bpy.context.view_layer.objects:
            _reset_parent_inverse(ob)
            mat_original = ob.matrix_local.copy()
            ob.matrix_local = mathutils.Matrix.Rotation(math.radians(-90.0), 4, 'X')
            _apply_rotation(ob)
            ob.matrix_local = mat_original @ mathutils.Matrix.Rotation(math.radians(90.0), 4, 'X')
        for child in ob.children:
            _fix_object(child, visited)
    except Exception as e:
        print(f"[Unity FBX] Error fixing object {ob.name}: {e}")

def _restore_visibility(state: ExportState):
    for ob in state.hidden_objects:
        ob.hide_set(True)
    for ob in state.disabled_objects:
        ob.hide_viewport = True
    for col in state.hidden_collections:
        col.hide_viewport = True
    for col in state.disabled_collections:
        col.collection.hide_viewport = True

# Main export function
SUPPORTED_TYPES = {'EMPTY', 'MESH', 'ARMATURE', 'FONT', 'CURVE', 'SURFACE'}

def export_unity_fbx(
    context, filepath,
    active_collection, selected_objects,
    deform_bones, leaf_bones,
    primary_bone_axis, secondary_bone_axis,
    tangent_space, triangulate_faces,
    apply_modifiers, export_animations,
    custom_fps, apply_scale_option,
    test_export=False
):
    state = ExportState()
    state.add_log("Preparing 3D model for Unity…")

    if test_export:
        filepath = os.path.join(tempfile.gettempdir(), "test_export.fbx")
        state.add_log(f"Test Export enabled: {filepath}", "35")

    root_objects = [ob for ob in bpy.data.objects if ob.type in SUPPORTED_TYPES and not ob.parent]

    if bpy.ops.object.mode_set.poll():
        bpy.ops.object.mode_set(mode="OBJECT")

    saved_selection_names = [ob.name for ob in context.selected_objects]

    # Prepare scene
    _unhide_collections(state, context.view_layer.layer_collection)
    _unhide_objects(state)
    _make_single_user_data(state)
    if apply_modifiers:
        _apply_object_modifiers(state)

    original_matrices = {ob.name: ob.matrix_local.copy() for ob in bpy.data.objects}

    try:
        state.add_log("Fixing coordinate axes for Unity…")
        for ob in root_objects:
            state.add_log(f"  Fixing {ob.name} ({ob.type})")
            _fix_object(ob)

        for name, data in state.shared_data.items():
            if name in bpy.data.objects:
                bpy.data.objects[name].data = data

        context.view_layer.update()
        _restore_visibility(state)

        bpy.ops.object.select_all(action='DESELECT')
        for name in saved_selection_names:
            ob = bpy.data.objects.get(name)
            if ob is not None:
                try:
                    ob.select_set(True)
                except Exception as e:
                    state.add_log(f"Could not reselect '{name}': {e}", "33")

        original_fps = context.scene.render.fps
        original_fps_base = context.scene.render.fps_base
        if custom_fps > 0:
            context.scene.render.fps = int(round(custom_fps))
            context.scene.render.fps_base = 1.0
            state.add_log(f"FPS override: {custom_fps}", "36")

        params = dict(
            filepath=filepath,
            apply_scale_options=apply_scale_option,
            object_types={'EMPTY', 'MESH', 'ARMATURE'},
            use_active_collection=active_collection,
            use_selection=selected_objects,
            use_armature_deform_only=deform_bones,
            add_leaf_bones=leaf_bones,
            primary_bone_axis=primary_bone_axis,
            secondary_bone_axis=secondary_bone_axis,
            use_tspace=tangent_space,
            use_triangles=triangulate_faces,
            bake_anim=export_animations,
            bake_anim_use_all_actions=export_animations,
        )

        state.add_log(f"Invoking FBX exporter: {params}")
        bpy.ops.export_scene.fbx(**params)

    except Exception as exc:
        state.add_log(f"ERROR: {exc}", "31")
        for ob in bpy.data.objects:
            if ob.name in original_matrices:
                try:
                    ob.matrix_local = original_matrices[ob.name]
                except Exception:
                    pass
        return {'CANCELLED'}, state.log

    finally:
        if custom_fps > 0:
            context.scene.render.fps = original_fps
            context.scene.render.fps_base = original_fps_base

        for ob in bpy.data.objects:
            if ob.name in original_matrices:
                try:
                    ob.matrix_local = original_matrices[ob.name]
                except Exception:
                    pass

    state.add_log("FBX file saved successfully.", "32")
    return {'FINISHED'}, state.log

# Operator
class ExportUnityFbx(Operator, ExportHelper):
    bl_idname = "export_scene.unity_fbx_jr"
    bl_label = "Export Unity FBX"
    bl_options = {'UNDO_GROUPED'}

    filename_ext = ".fbx"
    filter_glob: StringProperty(default="*.fbx", options={'HIDDEN'}, maxlen=255)

    # Selection
    active_collection: BoolProperty(name="Active Collection Only", description="Export active collection + children", default=False)
    selected_objects: BoolProperty(name="Selected Objects Only", description="Export selected objects only", default=False)

    # Meshes
    apply_modifiers: BoolProperty(name="Apply Modifiers", description="Apply viewport modifiers (skip armature)", default=True)
    tangent_space: BoolProperty(name="Export Tangents", description="Add binormal/tangent vectors for N-gons", default=False)
    triangulate_faces: BoolProperty(name="Triangulate Faces", description="Convert all faces to triangles", default=False)

    # Armatures
    deform_bones: BoolProperty(name="Only Deform Bones", description="Export only deforming bones", default=False)
    leaf_bones: BoolProperty(name="Add Leaf Bones", description="Add terminal bone to each chain", default=False)
    primary_bone_axis: EnumProperty(name="Primary Bone Axis",
        items=[('X',"X",""),('Y',"Y",""),('Z',"Z",""),('-X',"-X",""),('-Y',"-Y",""),('-Z',"-Z","")],
        default='Y')
    secondary_bone_axis: EnumProperty(name="Secondary Bone Axis",
        items=[('X',"X",""),('Y',"Y",""),('Z',"Z",""),('-X',"-X",""),('-Y',"-Y",""),('-Z',"-Z","")],
        default='X')

    # Animation
    export_animations: BoolProperty(name="Export Animations", description="Bake/export actions as clips", default=True)
    custom_fps: FloatProperty(name="FPS Override", description="0 = scene frame rate", default=0.0, min=0.0, max=960.0)

    # Scale
    apply_scale_option: EnumProperty(name="Scale", description="Scale handling on export",
        items=[('FBX_SCALE_NONE',"None","FBX units"), ('FBX_SCALE_UNITS',"Units","Recommended for Unity"),
               ('FBX_SCALE_CUSTOM',"Custom","Use scene custom scale"), ('FBX_SCALE_ALL',"All Local","Apply all local scales")],
        default='FBX_SCALE_UNITS')

    test_export: BoolProperty(name="Test Export", description="Export to temporary folder without overwriting", default=False)

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        box.label(text="Selection", icon='RESTRICT_SELECT_OFF')
        box.prop(self, "active_collection")
        box.prop(self, "selected_objects")
        box = layout.box()
        box.label(text="Meshes", icon='MESH_DATA')
        box.prop(self, "apply_modifiers")
        box.prop(self, "tangent_space")
        box.prop(self, "triangulate_faces")
        box = layout.box()
        box.label(text="Armatures", icon='ARMATURE_DATA')
        box.prop(self, "deform_bones")
        box.prop(self, "leaf_bones")
        row = box.row()
        row.label(text="Bone Axes:")
        split = box.split(factor=0.5)
        split.prop(self, "primary_bone_axis", text="Primary")
        split.prop(self, "secondary_bone_axis", text="Secondary")
        box = layout.box()
        box.label(text="Animation", icon='ANIM')
        box.prop(self, "export_animations")
        if self.export_animations:
            box.prop(self, "custom_fps")
        box = layout.box()
        box.label(text="Scale", icon='EMPTY_ARROWS')
        box.prop(self, "apply_scale_option", text="")
        layout.prop(self, "test_export")

    def execute(self, context):
        result, log = export_unity_fbx(
            context, self.filepath,
            self.active_collection, self.selected_objects,
            self.deform_bones, self.leaf_bones,
            self.primary_bone_axis, self.secondary_bone_axis,
            self.tangent_space, self.triangulate_faces,
            self.apply_modifiers, self.export_animations,
            self.custom_fps, self.apply_scale_option,
            self.test_export
        )
        if result == {'FINISHED'}:
            self.report({'INFO'}, f"Unity FBX saved: {self.filepath}")
        else:
            for line in log:
                self.report({'ERROR'}, line)
        return result

# Registration
def menu_func_export(self, context):
    self.layout.operator(ExportUnityFbx.bl_idname, text="Unity FBX")

def register():
    bpy.utils.register_class(ExportUnityFbx)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    bpy.utils.unregister_class(ExportUnityFbx)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

if __name__ == "__main__":
    register()
    bpy.ops.export_scene.unity_fbx_jr('INVOKE_DEFAULT')