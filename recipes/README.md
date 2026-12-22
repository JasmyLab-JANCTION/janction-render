# JANCTION AI 3D Recipes

Six 3D scenes an AI agent can make and render for you, each with the prompt, the Blender script, the real output and the
measured GPU time and price. No local Blender. No GPU required. No assets to download.

<table>
<tr>
<td width="33%" valign="top"><a href="architecture/"><img src="architecture/preview.webp" alt="Modern house at blue hour"></a><br><b><a href="architecture/">Modern house at blue hour</a></b><br>1920x1080 still · 7.46 GPU-s · 1 JPY</td>
<td width="33%" valign="top"><a href="interior/"><img src="interior/preview.webp" alt="Sunlit living room"></a><br><b><a href="interior/">Sunlit living room</a></b><br>1920x1080 still · 13.5 GPU-s · 2 JPY</td>
<td width="33%" valign="top"><a href="product/"><img src="product/preview.webp" alt="Perfume bottle hero shot"></a><br><b><a href="product/">Perfume bottle hero shot</a></b><br>1920x1080 still · 6.92 GPU-s · 1 JPY</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="turntable/"><img src="turntable/preview.webp" alt="Wristwatch 360-degree turntable"></a><br><b><a href="turntable/">Wristwatch 360-degree turntable</a></b><br>MP4, 96 frames · 182.48 GPU-s · 10 JPY</td>
<td width="33%" valign="top"><a href="game-assets/"><img src="game-assets/preview.webp" alt="Isometric dungeon treasure room"></a><br><b><a href="game-assets/">Isometric dungeon treasure room</a></b><br>1920x1080 still · 5.21 GPU-s · 1 JPY</td>
<td width="33%" valign="top"><a href="motion-graphics/"><img src="motion-graphics/preview.webp" alt="Liquid blobs loop"></a><br><b><a href="motion-graphics/">Liquid blobs loop</a></b><br>MP4, 96 frames · 201.99 GPU-s · 12 JPY</td>
</tr>
</table>

## With your own files

Two recipes start from what you already have.

<table>
<tr>
<td width="50%" valign="top"><a href="your-blend/"><img src="your-blend/preview.webp" alt="A slow push towards a house at blue hour"></a><br><b><a href="your-blend/">Your own .blend: test 10 frames, then the whole shot</a></b><br>MP4, 125 frames, the file's own settings · 464.35 GPU-s · 37 JPY</td>
<td width="50%" valign="top"><a href="batch-stills/"><img src="batch-stills/preview.webp" alt="A contact sheet of 20 products from five angles each"></a><br><b><a href="batch-stills/">20 products, 100 images, one command</a></b><br>100 stills, 1600x1600 · 873.3 GPU-s · 65 JPY</td>
</tr>
</table>

Measured on 2026-12-23, each with its own record in `benchmark.json`.

## Use a recipe

**From an AI agent** (Codex, ChatGPT, Claude, Claude Code, Gemini CLI ...). Connect JANCTION Render once
([quick start](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), then paste:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/architecture/scene.py

Ask for changes in plain words ("make it midday", "move the camera closer"), then for the final. Each recipe's `prompt.md`
also has a prompt that lets the agent write its own version from an empty scene.

**From a terminal** (needs [uv](https://docs.astral.sh/uv/); or `pip install janction-render` and drop the `uvx`):

```shell
git clone https://github.com/JasmyLab-JANCTION/janction-render.git && cd janction-render
uvx janction-render preview recipes/product/scene.py                      # a picture in seconds
uvx janction-render render recipes/product/scene.py --frames 1 --size 1920x1080 --samples 384 --wait
```

**With your own Blender** (the scripts ran on Blender 5.0 on the service and on 5.2 locally):

```shell
blender -b -P recipes/product/scene.py -P recipes/render_local.py -- --out out/product.png
```

## Measured on 2026-12-17

| Recipe | Output | Samples | GPU time | Submit to done | Charged | Previews before the final |
|---|---|---|---|---|---|---|
| [architecture](architecture/) | PNG still, 1920x1080 | 256 | 7.46 s | 8.2 s | 1 JPY | 5 |
| [interior](interior/) | PNG still, 1920x1080 | 256 | 13.5 s | 14.5 s | 2 JPY | 4 |
| [product](product/) | PNG still, 1920x1080 | 384 | 6.92 s | 7.8 s | 1 JPY | 2 |
| [turntable](turntable/) | MP4 video, 1280x720, 96 frames | 96 | 182.48 s | 55.5 s | 10 JPY | 2 |
| [game-assets](game-assets/) | PNG still, 1920x1080 | 256 | 5.21 s | 7.8 s | 1 JPY | 2 |
| [motion-graphics](motion-graphics/) | MP4 video, 1280x720, 96 frames | 96 | 201.99 s | 60.1 s | 12 JPY | 1 |

All six finals together: 417.6 GPU-seconds, 27 JPY. A new key starts with free credit and no card is needed
(current amounts: https://render.janction.jp/pricing).

How these were measured: on the public service, on an NVIDIA RTX PRO 6000 Blackwell, with a prepaid key and nothing else in the
queue. "GPU time" and "Charged" are the service's own record of the job (for the two videos: the 10-frame test plus the rest);
"Submit to done" is the time from sending the final to its last frame, not counting the upload and the download. Time on a GPU
shared between parts of the same job is divided between them, so a video can be charged less than GPU time x rate. Every
number, with the job id, is in each recipe's `benchmark.json` and in [benchmarks.json](benchmarks.json). When the GPUs are busy a
job waits in a queue and the agent is told the wait.

## What is in a recipe

| File | What it is |
|---|---|
| `README.md` | the picture, how to run it, what was measured |
| `prompt.md` | prompts to paste into your AI agent |
| `scene.py` | the Blender (bpy) script: it builds the scene, the camera and the frame range, nothing else |
| `preview.webp` | the real output (for the videos: the MP4 as an animated WebP, plus `result.mp4`) |
| `benchmark.json` | output settings, GPU seconds, seconds from submit to done, price charged, job id, preview rounds |

The scripts are single files with their helper functions inside, so an agent can read one file and change it.
[render_local.py](render_local.py) sets the size, the samples and the output for a local Blender, which the service does for
you.

Not the same thing as `janction-render recipe`, the command that saves the settings of a finished render for next time.
More small scenes with their scripts: https://render.janction.jp/examples

## Licence

MIT. The six scenes and the example `.blend` use no outside textures, models or fonts, so there is nothing else to credit there.
The furniture in the [batch-stills](batch-stills/) pictures is from Poly Haven (CC0); its page lists the models.
