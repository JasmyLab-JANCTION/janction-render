# Wristwatch 360-degree turntable

A watch with a blue dial and a leather strap turns once on a stand: a seamless 4-second loop.

![Wristwatch 360-degree turntable](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/turntable/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/turntable/scene.py --frames 1-96 --size 1280x720 --samples 96 --output mp4 --test --wait

# or with your own Blender
blender -b -P recipes/turntable/scene.py -P recipes/render_local.py -- --out out/turntable.mp4 --size 1280x720 --samples 96
```

## Measured

| | |
|---|---|
| Output | a 4-second MP4 (1280x720, 24 fps), Cycles, 96 samples, denoised |
| GPU time | 182.48 s (17.41 s for the 10-frame test + 165.07 s for the rest) |
| From submit to done | 55.5 s (and 18.5 s for the test before it) |
| Charged | 10 JPY |
| Previews before the final | 2, about 3.8 GPU-seconds each |
| Job id | `j_ce6b5746d492473d` (delivery check: OK, 96/96 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What is in the scene

- A watch built facing the camera, then parented to one empty that turns
- Linear keyframes from frame 1 to frame 97, rendered 1 to 96, so the last frame is not a copy of the first
- A strap made by sweeping a rectangle around an ellipse, with two rows of stitches
- A curved studio backdrop, a soft key, a rim strip and a top strip

## Make it yours

- "Make the dial green and the strap black."
- "Render the same turn as a GIF for a product page."
- "Slow it down to 8 seconds and add a second light that sweeps across the glass."
- "Use my own model instead: render a turntable of model.glb."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
