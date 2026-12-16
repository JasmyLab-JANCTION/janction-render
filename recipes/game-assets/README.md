# Isometric dungeon treasure room

A low-poly diorama with a treasure chest, torches, potions, barrels and a sword in a stone.

![Isometric dungeon treasure room](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/game-assets/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/game-assets/scene.py --frames 1 --size 1920x1080 --samples 256 --wait

# or with your own Blender
blender -b -P recipes/game-assets/scene.py -P recipes/render_local.py -- --out out/game-assets.png --samples 256
```

## Measured

| | |
|---|---|
| Output | a 1920x1080 still, Cycles, 256 samples, denoised |
| GPU time | 5.21 s |
| From submit to done | 7.8 s |
| Charged | 1 JPY |
| Previews before the final | 2, about 2.6 GPU-seconds each |
| Job id | `j_9084937e0f2c43e7` (delivery check: OK, 1/1 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What is in the scene

- A 6 x 6 tile base, walls from staggered blocks with a broken top row, a plank door
- Props as small functions: torch(), chest(), barrel(), crate(), so each one is easy to reuse
- A flat colour palette with emissive gems, potions and mushrooms
- An orthographic camera on the classic isometric diagonal, point lights at the torches

## Make it yours

- "Render each prop on its own with a transparent background, as a sprite sheet."
- "Make a daytime forest camp in the same style."
- "Add a slow 360-degree orbit of the diorama as an MP4."
- "Give me a clay render and a wireframe render of the same view."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
