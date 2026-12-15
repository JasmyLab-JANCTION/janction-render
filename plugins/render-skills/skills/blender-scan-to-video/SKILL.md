---
name: blender-scan-to-video
description: Turns a phone scan (a Gaussian splat .spz or 3DGS .ply from Scaniverse, Polycam or any splat trainer) into a short video - checks the file is a real splat, removes the capture's surroundings, picks the best side from a full-turn sheet, renders a camera sweep, push-in or rise in Blender 5.3 Cycles, and gives a vertical cut for Reels, Shorts and TikTok or a transparent version for compositing. Use when a user has a scan of an object, a statue, a product or a place and wants a clip of it.
license: MIT
metadata:
  author: JasmyLab Inc. (https://render.janction.jp)
  version: "0.1.0"
  related-skills: blender-turntable, blender-animation-delivery, blender-color-management
---

# Blender Scan to Video

A scan clip goes wrong in four ways: the file is a plain point cloud instead of a splat, the subject floats in the
sky and haze the phone also captured, the camera swings round to the side the phone never saw, or the video is cut
for a shape the subject does not fit. Check the file, let the camera stay on the sides that were scanned, and choose
the shape by the subject.

Blender reads Gaussian splats from version 5.3 (`bpy.ops.wm.spz_import` for SPZ, the PLY importer for a 3DGS .ply).
On a render service the scan file is the scene: nothing to model.

## Getting the file out of the scan app

- Scaniverse: open the scan in the Library, Share, Export Model, then SPZ (small) or PLY.
- Polycam: export Splat PLY. The plain PLY option is a point cloud without the splats.
- Other apps and trainers: the 3DGS .ply (the layout with `f_dc_0`, `opacity`, `scale_0`, `rot_0`).

SPZ is the compact one: the test scan below is 786,233 splats in 18 MB, about 180-195 MB as a 3DGS .ply with the same
colour detail. Check a file before sending it (only the header is read):

```python
import gzip, struct
from pathlib import Path

def splat_info(path):
    """Points and colour detail of a Gaussian splat file, or why it is not one."""
    p = Path(path)
    if p.suffix.lower() == ".spz":
        with gzip.open(p, "rb") as f:
            magic, version, points, sh = struct.unpack("<IIIB", f.read(13))
        if magic != 0x5053474E:
            return {"splat": False, "why": "not an SPZ file"}
        return {"splat": True, "format": f"spz v{version}", "points": points, "sh_degree": sh}
    with open(p, "rb") as f:
        head = f.read(1 << 16).split(b"end_header", 1)[0].decode("ascii", "replace")
    if not head.startswith("ply"):
        return {"splat": False, "why": "not a PLY file"}
    props = [l.split()[-1] for l in head.splitlines() if l.startswith("property")]
    points = next((int(l.split()[-1]) for l in head.splitlines() if l.startswith("element vertex")), 0)
    need = {"f_dc_0", "opacity", "scale_0", "rot_0"}
    if not need <= set(props):
        return {"splat": False, "points": points,
                "why": "a plain point cloud or mesh PLY (no " + ", ".join(sorted(need - set(props))) + "): export the splat"}
    rest = sum(1 for n in props if n.startswith("f_rest_"))
    return {"splat": True, "format": "3DGS ply", "points": points, "sh_degree": {0: 0, 9: 1, 24: 2, 45: 3}.get(rest, rest)}
```

The test scan: `{'splat': True, 'format': 'spz v2', 'points': 786233, 'sh_degree': 3}`.

## Scan to video on JANCTION Render (no local GPU)

`preset='scan'` does the whole job: Blender 5.3, the surroundings of the capture removed (`subject_only`), the colours
the app shows (Standard view transform), a 4-second camera move around the side you choose, 1280x720 at 64 samples,
plus a vertical cut.

1. `render_preview(scene_path='scan.spz', preset='scan')`: the whole turn in one sheet of 24 small frames labelled in
   degrees (0 = front, counter-clockwise seen from above). Pick the side that shows the subject best and was scanned
   well.
2. `render_preview(scene_id=..., preset='scan', camera_move='arc', camera_angle=150)`: the start, two frames between
   and the end of the move around that side.
3. `render_final(scene_id=..., preset='scan', camera_move='arc', camera_angle=150, test='contiguous')`: 10 frames on
   the final path, checked for black or broken frames, with the measured price of the whole clip.
4. The full clip with the `render_final_args` the test returns, after the user agrees to that price.

When the agent cannot read files on the user's computer (a chat in the browser), ask the user to upload the scan on
JANCTION Render's upload page and pass the link it gives in `scene_url`.

Measured on the test scan (786,233 splats): the full-turn sheet 25 GPU seconds and the move preview 5, both inside
the free daily preview time; the 10-frame test 2.1 GPU seconds per frame, 2 JPY; the full 96 frames 180 GPU seconds,
54 seconds, 11 JPY. The delivery check passed: 96 of 96 frames, 1280x720, 24 FPS, 4 seconds. The estimate before
the test said 92 JPY because the scene had no measured final yet; trust the figure after the test.

## Moves and options

| Argument | What it does |
|---|---|
| `camera_move='arc'` | Sweeps 80 degrees around `camera_angle` (the preset's choice) |
| `'push_in'` / `'pull_back'` | Moves closer to the subject / starts close and reveals the whole |
| `'rise'` | From low to looking down: good for a statue or a building (tested on the scan below) |
| `orbit_frames` | Length in frames (96 in the preset: 4 s at 24 FPS); pass `fps` with it |
| `orbit_elevation`, `orbit_distance` | Height in degrees (18) and distance multiplier (1.0) |
| `subject_only=False` | Keeps the whole capture: for a room or a landscape, where the scene is the subject |
| `reduce_points=True` | Over 2 million splats: renders the most visible ones and drops the faint and tiny ones (at most half) |
| `transparent=True` | Soft-edged alpha for compositing; with `output='webm'`, `'png'` or `'prores4444'` (MP4 has no alpha) |
| `deliver=['vertical', 'square', 'x']` | Extra MP4s made from the frames, no extra GPU time |

Use the same `camera_move`, `camera_angle`, `subject_only` and `reduce_points` in the preview and the final.

## Choosing the shape

The vertical cut keeps the subject whole: cropped when it fits a 9:16 frame, otherwise the whole 16:9 frame on a
blurred copy of itself. The test scan is a wide lizard on a block, 271% of a vertical crop, so it came back padded.

- Wide subjects (an animal, a car, a sofa): keep 16:9 and use the padded vertical or `'square'`.
- Tall subjects (a statue, a bottle, a plant, a person-height sculpture): render vertical directly with
  `width=1080, height=1920`. A wide subject rendered vertical ends up small in the middle of the frame.

## When it goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| Coloured dots, no surfaces | A point-cloud PLY, not a splat | `splat_info`; export Splat PLY or SPZ |
| Refused with `splat_too_large` | Over the 2 million splat limit | Crop the scan in the app, or `reduce_points=True` |
| The subject floats in sky, haze or a room | The capture around it | `subject_only=True` (the preset's default) |
| Most of a room or a street is gone | `subject_only` treated it as surroundings | `subject_only=False` |
| Holes and smears on one side or underneath | The phone never saw that part | Another `camera_angle`: the full-turn sheet shows the thin sides |
| Colours duller than in the app (rendering locally) | Blender's default AgX view transform | Standard view transform, look None |
| Grey background | A splat file has no world; a grey one is added | `transparent=True` and composite, or accept the plain grey |
