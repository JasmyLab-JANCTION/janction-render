"""Render a recipe with your own Blender instead of JANCTION Render.

A recipe's scene.py only builds the scene, the camera and the frame range. On JANCTION Render the
service sets the size, the samples and the output. For a local Blender this helper does the same job:

    blender -b -P recipes/architecture/scene.py -P recipes/render_local.py -- --out out/architecture.png
    blender -b -P recipes/turntable/scene.py    -P recipes/render_local.py -- --out out/turntable.mp4

Options (after the `--`):
    --out PATH        .png for one frame, .mp4 for the scene's whole frame range (default: render.png)
    --size WxH        default 1920x1080
    --samples N       Cycles samples, default 128
    --frame N         which frame to render for a .png (default: the scene's first frame)
    --cpu             do not use the GPU

It was run with Blender 5.2 on Windows; the scenes themselves run on Blender 5.0 on the service.
"""
import os
import sys

import bpy


def option(name, default=None):
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if name in args:
        i = args.index(name)
        return args[i + 1] if i + 1 < len(args) else default
    return default


def flag(name):
    return "--" in sys.argv and name in sys.argv[sys.argv.index("--") + 1:]


def use_gpu(scene):
    """Turn on every GPU Cycles can find (OptiX, CUDA, HIP, Metal, oneAPI); fall back to the CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        found = [d for d in prefs.devices if d.type == kind]
        if found:
            for device in prefs.devices:
                device.use = device.type == kind
            scene.cycles.device = "GPU"
            return kind
    scene.cycles.device = "CPU"
    return "CPU"


scene = bpy.context.scene
out = os.path.abspath(option("--out", "render.png"))
width, height = (int(v) for v in option("--size", "1920x1080").lower().split("x"))
os.makedirs(os.path.dirname(out), exist_ok=True)

scene.render.engine = "CYCLES"
scene.render.resolution_x, scene.render.resolution_y = width, height
scene.render.resolution_percentage = 100
scene.cycles.samples = int(option("--samples", "128"))
scene.cycles.use_denoising = True
device = "CPU" if flag("--cpu") else use_gpu(scene)
print(f"render_local: {width}x{height}, {scene.cycles.samples} samples, device {device}, to {out}")

if out.lower().endswith(".mp4"):
    if hasattr(scene.render.image_settings, "media_type"):      # Blender 5.0 and later
        scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = out
    bpy.ops.render.render(animation=True)
else:
    scene.frame_set(int(option("--frame", str(scene.frame_start))))
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
print("render_local: done")
