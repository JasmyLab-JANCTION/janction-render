---
name: blender-ai-video-guides
description: Renders guide frames for AI video models from a Blender layout - a keyframed camera move, beauty frames to use as the first and last frame of image-to-video, and a depth video with one fixed range for the whole shot so it does not flicker - at the model's own size, frame count and FPS. Use when a user wants to steer an AI video generator (image-to-video, first and last frame, depth-controlled video-to-video in ComfyUI and similar tools) with a 3D layout, a blockout or their own model.
license: MIT
metadata:
  author: JasmyLab Inc. (https://render.janction.jp)
  version: "0.1.0"
  related-skills: blender-scene-preflight, blender-render-settings, blender-animation-delivery
---

# Blender AI Video Guides

AI video models paint surfaces well and hold a camera path and a layout badly. Block out the layout and the camera
move in Blender, render guides, and let the model paint over them. Three things spoil the guides:

1. Size, frame count or FPS differ from what the model generates, so the tool resamples and the motion drifts.
2. The depth is normalised per frame (a Normalize node, auto levels), so the whole map breathes as the camera moves.
3. The depth is saved through the view transform (AgX, Filmic), which bends the values.

## What to render

| Guide | From | Feeds |
|---|---|---|
| First and last frame | Beauty PNGs of frame 1 and the last frame | Image-to-video, first-and-last-frame modes |
| Depth video | Mist pass, one range for the shot, near = white | Depth control (ControlNet depth, video-to-video with a depth input) |
| Beauty video | The normal render | Video-to-video from the render itself, a timing reference |

Ask which tool and model the user feeds, then match it before anything else: resolution, FPS and the number of frames
it generates. Render exactly that many frames at that FPS. Some models only take counts such as 4n + 1; the example
below is 81 frames at 16 FPS (5 seconds) at 832x480. Keep motion blur off: guides should be crisp.

## Camera and depth helpers

Tested on Blender 5.0 and 5.2. `guide_camera` keyframes a move around the subject; `depth_guide` measures the nearest
and farthest subject point over every frame of that move and sets the mist range once, so the depth never
re-normalises. Call `depth_guide` after the camera is animated.

```python
import bpy, math
from mathutils import Vector

def subject_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    center = sum(pts, Vector()) / len(pts)
    return pts, center, max((p - center).length for p in pts)

def guide_camera(objs, frames=81, fps=16, angle_deg=-90.0, arc_deg=0.0, start=3.0, end=2.0, height=0.35, lens=35):
    """angle_deg: where the camera looks from (-90 = front, from -Y). arc_deg: sweep around the subject.
    start / end: distance in subject radii (start > end pushes in, start < end pulls back)."""
    s = bpy.context.scene
    s.frame_start, s.frame_end = 1, frames
    s.render.fps, s.render.fps_base = fps, 1.0
    s.render.use_motion_blur = False
    _, center, radius = subject_bounds(objs)
    cam = bpy.data.objects.new("CAM_Guide", bpy.data.cameras.new("CAM_Guide"))
    cam.data.lens = lens
    s.collection.objects.link(cam)
    s.camera = cam
    aim = bpy.data.objects.new("CAM_Aim", None)
    s.collection.objects.link(aim)
    aim.location = center
    c = cam.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "BEZIER"   # eases in and out
    steps = 4                                                                 # keys along the arc keep it round
    for k in range(steps + 1):
        t = k / steps
        d = (start + (end - start) * t) * radius
        a = math.radians(angle_deg + arc_deg * (t - 0.5))
        cam.location = center + Vector((math.cos(a) * d, math.sin(a) * d, height * d))
        cam.keyframe_insert("location", frame=round(1 + (frames - 1) * t))
    return cam

def depth_guide(objs, near_white=True, bits="8", margin=0.05, directory="//guides/"):
    """Mist pass with ONE range for the whole shot, written by a File Output node as grey PNGs.
    The beauty stays the main render output."""
    s = bpy.context.scene
    s.render.use_compositing = True
    bpy.context.view_layer.use_pass_mist = True
    pts, _, _ = subject_bounds(objs)
    near, far = math.inf, 0.0
    for f in range(s.frame_start, s.frame_end + 1):
        s.frame_set(f)
        eye = s.camera.matrix_world.translation
        ds = [(p - eye).length for p in pts]
        near, far = min(near, min(ds)), max(far, max(ds))
    s.frame_set(s.frame_start)
    span = far - near
    s.world = s.world or bpy.data.worlds.new("World")
    m = s.world.mist_settings
    m.start, m.depth, m.falloff = max(0.0, near - margin * span), span * (1 + 2 * margin), "LINEAR"

    tree = s.compositing_node_group or bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
    s.compositing_node_group = tree
    nodes, links = tree.nodes, tree.links
    rl = next((n for n in nodes if n.bl_idname == "CompositorNodeRLayers"), None) or nodes.new("CompositorNodeRLayers")
    if not any(n.bl_idname == "NodeGroupOutput" for n in nodes):          # keep the beauty as the main output
        if not any(i.in_out == "OUTPUT" for i in tree.interface.items_tree):
            tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        links.new(rl.outputs["Image"], nodes.new("NodeGroupOutput").inputs[0])
    src = rl.outputs["Mist"]
    if near_white:                      # the usual depth-map convention: near is bright
        inv = nodes.new("CompositorNodeInvert")
        links.new(src, inv.inputs["Color"])
        src = inv.outputs["Color"]
    fo = nodes.new("CompositorNodeOutputFile")
    fo.name = "Depth"
    fo.directory, fo.file_name = directory, "depth_"
    fo.save_as_render = False           # data, not a picture: no AgX / Filmic on it
    fo.format.media_type = "IMAGE"      # a new File Output node starts as multilayer EXR
    fo.format.file_format = "PNG"
    fo.format.color_mode = "RGB" if bits == "8" else "BW"
    fo.format.color_depth = bits
    fo.file_output_items.clear()
    fo.file_output_items.new("RGBA", "depth")
    links.new(src, fo.inputs["depth"])
    print(f"JR_DEPTH_RANGE near={near:.3f} far={far:.3f}")
    return near, far
```

- `bits="8"` writes 8-bit RGB PNGs, which every loader reads. `bits="16"` writes 16-bit grey for more precision.
- `near_white=False` if the tool expects near = dark.
- The range covers the subject over the whole move. Floor nearer than the subject clips to white; the sky and anything
  beyond the subject go black. Pass more objects to widen it, at the cost of contrast on the subject.
- Mist works in Cycles and EEVEE, so the depth does not depend on the engine.

## Building the layout

A blockout, Poly Haven assets or the user's own model. The scene below is the tested example: an armchair and a plant on
a wood floor, the camera sweeping 40 degrees while it pushes in.

```python
import jr_assets          # JANCTION Render's helper; locally, import the files yourself

chair = jr_assets.import_model("ArmChair_01")
plant = jr_assets.import_model("potted_plant_01", location=(0.85, 0.45, 0.0))
bpy.ops.mesh.primitive_plane_add(size=24)
jr_assets.apply(bpy.context.object, jr_assets.material("wood_floor", scale=12.0))
jr_assets.world_hdri("st_fagans_interior", strength=0.9)

subject = [o for o in chair + plant if o.type == "MESH"]
guide_camera(subject, frames=81, fps=16, angle_deg=-115, arc_deg=40, start=3.4, end=2.1, height=0.32)
depth_guide(subject)
```

The user's own model: remove Blender's startup cube, then import the file.

```python
import os
c = bpy.data.objects.get("Cube")
if c is not None and c.type == "MESH" and len(c.data.vertices) == 8:
    bpy.data.objects.remove(c, do_unlink=True)
try:
    import jr_assets                         # on JANCTION Render: the files sent in assets
    model = jr_assets.path("my_model.glb")
except ImportError:                      # local Blender: the file next to the saved .blend
    model = bpy.path.abspath("//my_model.glb")
bpy.ops.import_scene.gltf(filepath=model)
subject = [o for o in bpy.context.selected_objects if o.type == "MESH"]
```

The model repaints every surface, so the beauty only has to read clearly: 16-32 samples with denoising is enough for
guides. When a beauty frame becomes the first frame of image-to-video, render that frame at full quality. In a scene
the user made, ask before changing its engine, lights or materials for this.

## Rendering on JANCTION Render (no local GPU)

1. `render_preview(scene_script=..., assets=['polyhaven:ArmChair_01', ...], frames='1,27,54,81')` to check the move.
   A preview shows the beauty only; it writes no depth.
2. `render_final(..., width=832, height=480, samples=32, fps=16, file_outputs=True, test='contiguous')` renders
   10 frames on the final path and returns the measured time, a frame check and the price of the full range.
   Pass `fps`: the script's FPS is not read for a script scene (default 24).
3. After the user agrees to the price, `render_final(**final_test.render_final_args)`.
4. `render_download(job_id, only='all')`: `frame_0001.png`... (beauty), `fo01s01_0001.png`... (depth: File Output
   node 1, item 1, frame 1) and `output.mp4`.

Do not use `orbit` or `camera_move` here: the service's camera replaces the scene camera after the script runs, and
the depth range measured in the script no longer fits it. Send the user's own model as a local path in `assets`; it
arrives with the same file name (`jr_assets.path(name)`).

Measured on the example: 1.0 GPU second per frame, 81 frames in 35 seconds for 6 JPY, plus 1 JPY for the 10-frame
test.

Locally: `blender -b -P scene.py -a`. Without a saved .blend, pass an absolute `directory` to `depth_guide`.

## Encode and check

```bash
ffmpeg -framerate 16 -i fo01s01_%04d.png -c:v libx264 -pix_fmt yuv420p -crf 12 depth.mp4
ffmpeg -i output.mp4 -i depth.mp4 -filter_complex "[0:v][1:v]hstack=inputs=2,format=yuv420p" side_by_side.mp4
```

```python
import glob, numpy as np
from PIL import Image
fs = sorted(glob.glob("fo01s01_*.png"))
nums = [int(f[-8:-4]) for f in fs]
assert nums == list(range(1, len(fs) + 1)), "missing or extra depth frames"
means = [np.asarray(Image.open(f).convert("L"), dtype=np.float32).mean() for f in fs]
jump = float(np.abs(np.diff(means)).max())
print(f"frames {len(fs)}, mean first {means[0]:.1f} last {means[-1]:.1f}, largest jump {jump:.2f}")
print("all black:", sum(m < 1 for m in means), " all white:", sum(m > 254 for m in means))
```

Pass when the depth count equals the beauty count, the numbering is contiguous, no frame is all black or all white,
the largest jump between neighbouring frames is small (1.3 of 255 on the example) and a push-in gets brighter
steadily. Look at `side_by_side.mp4`: the depth silhouettes must sit on the beauty.

## When it goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| Depth pulses or flickers | Per-frame normalising | One range for the shot (`depth_guide`) |
| Depth all white or all black | Range measured before the camera moved, or the camera was replaced | Call `depth_guide` after `guide_camera`; no `orbit` / `camera_move` |
| Depth looks contrasty or curved | Saved through the view transform | `save_as_render = False` |
| `enum "PNG" not found` | A new File Output node is multilayer EXR | Set `format.media_type = "IMAGE"` first |
| The AI video drifts or stutters | Frame count or FPS differ from the model | Render its exact count and FPS |
| No depth files from JANCTION Render | A preview, or `file_outputs` not set | A final with `file_outputs=True` |
