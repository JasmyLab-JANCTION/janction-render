# Liquid blobs loop

Pearl-coloured liquid drops merge and split in a seamless 4-second loop.

![Liquid blobs loop](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/motion-graphics/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/motion-graphics/scene.py --frames 1-96 --size 1280x720 --samples 96 --output mp4 --test --wait

# or with your own Blender
blender -b -P recipes/motion-graphics/scene.py -P recipes/render_local.py -- --out out/motion-graphics.mp4 --size 1280x720 --samples 96
```

## Measured

| | |
|---|---|
| Output | a 4-second MP4 (1280x720, 24 fps), Cycles, 96 samples, denoised |
| GPU time | 201.99 s (18.17 s for the 10-frame test + 183.82 s for the rest) |
| From submit to done | 60.1 s (and 19.2 s for the test before it) |
| Charged | 12 JPY |
| Previews before the final | 1, about 3.7 GPU-seconds each |
| Job id | `j_d06afbcba96446a6` (delivery check: OK, 96/96 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What is in the scene

- Ten metaball elements whose paths are whole turns per loop, so the motion closes exactly
- Keys that run past both ends of the range, so the curves are smooth at the loop point
- A layer-weight colour ramp on a metallic, clear-coated surface
- A curved backdrop and three coloured area lights

## Make it yours

- "Use my brand colours: #0b5fff and #ff5c39."
- "Make a vertical 1080x1920 version for a phone background."
- "Slow it to an 8-second loop for a website hero section and give me an MP4 and a WebM."
- "Put my logo text in the middle and let the liquid move behind it."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
