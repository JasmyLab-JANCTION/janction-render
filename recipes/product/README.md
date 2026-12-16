# Perfume bottle hero shot

A glass bottle with liquid, a gold cap and a label, on black podiums in front of a glowing disc.

![Perfume bottle hero shot](preview.webp)

Rendered on JANCTION Render on 2026-12-17. No local Blender, no GPU, no assets to download: `scene.py` makes everything.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/product/scene.py

It comes back in seconds with a picture and a verdict. Then ask for changes in plain words, and for the final when you like it.
To have the agent write its own version from an empty scene, use the prompt in [prompt.md](prompt.md).

## Run it yourself

```shell
# on JANCTION's GPUs (a free key is made on first use)
uvx janction-render render recipes/product/scene.py --frames 1 --size 1920x1080 --samples 384 --wait

# or with your own Blender
blender -b -P recipes/product/scene.py -P recipes/render_local.py -- --out out/product.png --samples 384
```

## Measured

| | |
|---|---|
| Output | a 1920x1080 still, Cycles, 384 samples, denoised |
| GPU time | 6.92 s |
| From submit to done | 7.8 s |
| Charged | 1 JPY |
| Previews before the final | 2, about 2.8 GPU-seconds each |
| Job id | `j_a3b63211dd744940` (delivery check: OK, 1/1 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). Prices can change: https://render.janction.jp/pricing

## What is in the scene

- A bevelled glass body with a separate liquid volume, a dip tube, a collar and an octagonal cap
- Text objects for the label (the default Blender font)
- A mirror-black floor, onyx podiums, an emissive disc with a thin gold ring
- Two strip lights for the glass edges, a soft top light, depth of field at f/6.3

## Make it yours

- "Change the liquid to pale pink and the metal to silver."
- "Render it with a transparent background for a web page."
- "Make a vertical 1080x1920 version for a story ad."
- "Add a slow 360-degree turn and render it as an MP4."

## Licence

MIT, like the rest of this repository. The scene uses no outside textures, models or fonts, so the script, the picture and
anything you make from them are yours to use.
