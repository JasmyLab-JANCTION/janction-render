---
name: blender-web-hero
description: Makes a 3D background loop for a website hero section with Blender - a seamless short loop in the site's colours, a 16:9 and a 9:16 (phone) version, H.264 MP4 and VP9 WebM sized for the web, a poster image, and HTML or React markup with a still fallback for prefers-reduced-motion. Use when a user building a site or landing page (often with Claude Code or Codex) wants a 3D hero video, an animated background or a looping product or logo animation on the page.
license: MIT
metadata:
  author: JasmyLab Inc. (https://render.janction.jp)
  version: "0.1.0"
  related-skills: blender-turntable, blender-animation-delivery, blender-color-management, blender-render-settings
---

# Blender Web Hero

A hero loop has three jobs: look like the site, loop without a visible jump, and not slow the page down. Plan the loop
in Blender, render the frames once, and make every web file from those frames with ffmpeg on the machine (no GPU).

## Before building the scene

Read the site first: the page background colour, two to four brand colours, where the headline sits, and the breakpoint
where the layout turns into one column. Write them into the scene script (`hero_loop.py` next to this file shows the
pattern):

| Site fact | In the scene |
|---|---|
| Page background `#0b1020` | World colour, converted from sRGB hex to linear, view transform Standard |
| Brand colours | Base Color of the main materials (same conversion) |
| Headline on the left | Subject shifted right; the left third stays quiet |
| One column on phones | A separate 9:16 render with the subject centred, not a crop of the 16:9 one |

Use the **Standard** view transform when the video must melt into the page background. AgX and Filmic tone-map the
world colour, so the edge of the video shows as a slightly different rectangle on the page. For a video that sits in a
frame (a card, a device mock-up) keep the scene's own view transform.

## Exact loop

Everything that moves must return to its start on frame N + 1, outside the range: then frame N is one step before frame
1 and the loop has no repeated frame. Use whole turns (360 degrees x k) and linear keys.

```python
import bpy, math
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"   # constant speed, no ease at the seam
N = 120                                                                       # 4 s at 30 fps
pivot.rotation_euler = (0, 0, 0);        pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.tau); pivot.keyframe_insert("rotation_euler", frame=N + 1)
```

Avoid motion that cannot close: simulations, noise modifiers without a loop, particles, and camera moves that end
somewhere else. Keep motion blur off (a blurred frame N does not match a sharp frame 1). Slow is better than busy: one
turn in 4 to 8 seconds reads as calm behind text.

Check the seam on the rendered frames: the difference between the last and the first frame should be no larger than
between two neighbouring frames.

```
ffmpeg -i frame_0120.png -i frame_0001.png -lavfi ssim -f null -   # seam
ffmpeg -i frame_0001.png -i frame_0002.png -lavfi ssim -f null -   # a normal step; the two "All:" values should match
```

## Render

Render PNG frames once, then encode (see blender-animation-delivery for the frame checks).

| Version | Size | Frames | Notes |
|---|---|---|---|
| Desktop | 1920x1080 | 120 at 30 fps | 1280x720 is often enough behind text and costs about a third |
| Phone | 720x1280 or 1080x1920 | 120 at 30 fps | Subject centred and a little further away; leave room for the headline |

With JANCTION Render (cloud GPUs, no local Blender): `render_preview(scene_path="hero_loop.py", frames="1,31,61,91")`
shows four moments of the loop; then `render_final(..., width=1920, height=1080, fps=30, frame_start=1, frame_end=120,
test="contiguous")` renders 10 frames through the final path and returns the measured price of the full range; render
the full range after the user agrees. Pass `fps=30` (the default is 24). `deliver=["vertical"]` makes a 9:16 file from
the same frames at no extra GPU time, but when the subject is off-centre it pads with a blurred copy, so a hero for
phones is better rendered as its own 9:16 version. From a terminal: `uvx janction-render render hero_loop.py --frames 1-120 --fps 30`.

One measured example (2026-12-11, `hero_loop.py` as shipped, Cycles 128 samples, JANCTION Render, test and full range
together): 1920x1080, 120 frames: 336 GPU seconds, 26 JPY, 131 seconds of rendering (40 s test + 91 s full range).
720x1280 (`LAYOUT = "tall"`), 120 frames: 189 GPU seconds, 13 JPY, 65 seconds (15 s + 50 s). Your scene's time depends on
its geometry, materials and lights: run the 10-frame test before quoting a price.

## Encode for the web (local ffmpeg, no GPU)

```
# desktop
ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -movflags +faststart -an hero-1920.mp4
ffmpeg -framerate 30 -i frame_%04d.png -c:v libvpx-vp9 -b:v 0 -crf 36 -row-mt 1 -pix_fmt yuv420p -an hero-1920.webm
# lighter desktop file
ffmpeg -framerate 30 -i frame_%04d.png -vf scale=1280:-2:flags=lanczos -c:v libx264 -preset slow -crf 26 -pix_fmt yuv420p -movflags +faststart -an hero-1280.mp4
# poster (the first frame, shown before the video plays and to reduced-motion users)
ffmpeg -i frame_0001.png -c:v libwebp -quality 80 hero-poster.webp
```

`-an` drops the audio track (a muted autoplay video needs none), `+faststart` lets the video start before it is fully
downloaded, and `yuv420p` is what every browser decodes. Raise CRF if the file is too large; dark gradients band first,
so check the background after each step. Sizes from the measured example above (4 s, the commands above): hero-1920.mp4
646 KB, hero-1920.webm 593 KB, hero-1280.mp4 308 KB, hero-1280.webm 321 KB, 720x1280 tall MP4 213 KB and WebM 238 KB,
posters 26 KB and 10 KB. Other scenes differ: busy textures and noise make larger files.

## On the page

```html
<section class="hero">
  <video class="hero-video" autoplay muted loop playsinline preload="metadata"
         poster="/media/hero-poster.webp" aria-hidden="true">
    <source src="/media/hero-tall.webm" type="video/webm" media="(max-width: 700px)">
    <source src="/media/hero-tall.mp4"  type="video/mp4"  media="(max-width: 700px)">
    <source src="/media/hero-1920.webm" type="video/webm">
    <source src="/media/hero-1920.mp4"  type="video/mp4">
  </video>
  <img class="hero-still" src="/media/hero-poster.webp" alt="" aria-hidden="true">
  <div class="hero-copy"><h1>Headline</h1></div>
</section>
```

```css
.hero { position: relative; overflow: hidden; background: #0b1020; }   /* same colour as the video's world */
.hero-video, .hero-still { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.hero-still { display: none; }
@media (prefers-reduced-motion: reduce) {
  .hero-video { display: none; }
  .hero-still { display: block; }
}
```

Browsers only autoplay a video that is `muted`, and iOS Safari only plays it inline with `playsinline`. The `media`
attribute on `<source>` is read once when the page loads, which is enough for a hero (it does not switch on rotation).
Keep the headline in HTML, not in the video, so it stays readable, translatable and indexed.

React (or Next.js) with the same rules, and a check that also stops the video when reduced motion is turned on later:

```tsx
import { useEffect, useRef, useState } from "react";

export function HeroVideo() {
  const ref = useRef<HTMLVideoElement>(null);
  const [still, setStill] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => { setStill(mq.matches); if (mq.matches) ref.current?.pause(); };
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, []);
  if (still) return <img className="hero-still" src="/media/hero-poster.webp" alt="" aria-hidden />;
  return (
    <video ref={ref} className="hero-video" autoPlay muted loop playsInline preload="metadata"
           poster="/media/hero-poster.webp" aria-hidden>
      <source src="/media/hero-tall.webm" type="video/webm" media="(max-width: 700px)" />
      <source src="/media/hero-tall.mp4" type="video/mp4" media="(max-width: 700px)" />
      <source src="/media/hero-1920.webm" type="video/webm" />
      <source src="/media/hero-1920.mp4" type="video/mp4" />
    </video>
  );
}
```

## Before you ship

- The loop seam check above passes, and the video edge does not show against the page background on a real screen.
- The poster is the first frame, so the page does not jump when the video starts.
- The phone version is a 9:16 render, with the subject clear of the headline.
- The files are served with a long cache lifetime; the hero is the first thing the page loads.
- With reduced motion turned on in the OS, the page shows the still image.
