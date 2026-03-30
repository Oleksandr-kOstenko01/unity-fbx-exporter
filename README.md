# Unity FBX Exporter for Blender

A small Blender addon for exporting FBX files with settings optimized for Unity.

This tool was made as a beginner technical art / pipeline practice project to simplify Blender → Unity export and reduce common manual mistakes.

## Main Features

* Export FBX directly from **File > Export**
* Automatically applies **Blender → Unity axis correction**
* Temporarily unhides supported objects and collections for safer export
* Restores original **scene visibility** after export
* Preserves and restores **object transforms**
* Can convert shared mesh data to **single-user meshes** when needed
* Optional **Apply Modifiers** (skips armature modifiers)
* Supports exporting:

  * **Selected Objects Only**
  * **Active Collection Only**
* Includes armature export options:

  * **Only Deform Bones**
  * **Add Leaf Bones**
  * custom **Bone Axis** settings
* Supports animation export
* Includes **FPS Override**
* Includes **Test Export** mode for temporary export without overwriting files

## Why I made this

When exporting assets from Blender to Unity, it’s easy to forget settings or run into small orientation / export issues.

I made this addon as a small workflow helper to automate some of those repetitive steps and practice Blender tool development.

## Installation

1. Download the `.py` file
2. Open **Blender**
3. Go to **Edit > Preferences > Add-ons**
4. Click **Install...**
5. Select the addon file
6. Enable **Unity FBX Exporter**

## How to use

Go to:

**File > Export > Unity FBX Exporter**

Then choose your export settings and save the FBX file.

## Export Options

* **Selected Objects Only**
* **Active Collection Only**
* **Apply Modifiers**
* **Export Tangents**
* **Triangulate Faces**
* **Only Deform Bones**
* **Add Leaf Bones**
* **Export Animations**
* **FPS Override**
* **Test Export**

## Tech

* Python
* Blender Python API (`bpy`)
* FBX export workflow
* Unity-oriented pipeline logic

## Notes

This is a small learning / portfolio project, but it was built with a practical workflow in mind.

Possible future improvements:

* batch export
* export presets
* naming checks
* better logging UI

## Author

**Olexander Kostenko**
