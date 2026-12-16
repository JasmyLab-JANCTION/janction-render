# Modern house at blue hour

A two-storey glass house with a pool, garden lights and a dusk sky.

![Modern house at blue hour](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/architecture/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/architecture/scene.py --frames 1 --size 1920x1080 --samples 256 --wait

# or with your own Blender
blender -b -P recipes/architecture/scene.py -P recipes/render_local.py -- --out out/architecture.png --samples 256
```

## Measured

| | |
|---|---|
| Output | a 1920x1080 still, Cycles, 256 samples, denoised |
| GPU time | 7.46 s |
| From submit to done | 8.2 s |
| Charged | 1 JPY |
| Previews before the final | 5 (1 stopped on a script error, not charged), about 3.1 GPU-seconds each |
| Job id | `j_561c4390ec2c4267` (delivery check: OK, 1/1 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What Codex made from the prompt

[![The same prompt, written by Codex](codex/preview.webp)](codex/)

We also gave this prompt to Codex (with our OK for the final written in) and nothing but JANCTION Render connected. It wrote
its own script, looked at
3 previews and gave a price in 4 min 6 s; the 1920x1080 final took 11.82 GPU-seconds and was charged
2 JPY (job `j_789a9d8e4b924311`). Its script and the whole run: [codex/](codex/).

## What is in the scene

- A house built from boxes with bevelled edges: concrete, timber cladding and glass
- A pool with a clear water surface and lights under the water
- Trees and cypresses made from noise-shaped spheres, hills behind
- A physical sky at a 0.6 degree sun height, area lights in the rooms, AgX colour

## Make it yours

- "Make it midday with a clear sky and hard shadows."
- "Move the camera to the garden side, at eye level."
- "Add a 4-second slow push-in towards the living room and render it as an MP4."
- "Swap the pool for a timber deck with two chairs."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
