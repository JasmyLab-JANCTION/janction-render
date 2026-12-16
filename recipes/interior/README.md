# Sunlit living room

Afternoon sun through sheer curtains onto an oak floor, a sofa and a reading corner.

![Sunlit living room](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/interior/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/interior/scene.py --frames 1 --size 1920x1080 --samples 256 --wait

# or with your own Blender
blender -b -P recipes/interior/scene.py -P recipes/render_local.py -- --out out/interior.png --samples 256
```

## Measured

| | |
|---|---|
| Output | a 1920x1080 still, Cycles, 256 samples, denoised |
| GPU time | 13.5 s |
| From submit to done | 14.5 s |
| Charged | 2 JPY |
| Previews before the final | 4, about 3.4 GPU-seconds each |
| Job id | `j_011b949b04214445` (delivery check: OK, 1/1 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What is in the scene

- A 6.6 x 5.2 m room with a window wall, mullions and translucent curtains
- A procedural plank floor (Brick Texture), furniture grouped on empties so it is easy to move
- Leaves outside the window that break the sun into dappled light
- A physical sky plus one sun lamp, a soft fill at the window, a warm lamp

## Make it yours

- "Make it an overcast morning: soft light, no direct sun."
- "Change the armchair to dark green velvet."
- "Give me three camera angles of the same room as three stills."
- "Turn it into a bedroom of the same size."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
