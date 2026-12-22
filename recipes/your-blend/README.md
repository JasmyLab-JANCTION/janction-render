# Your own .blend: test 10 frames, then the whole shot

You have a finished scene and a slow or busy GPU. Send the `.blend`; the service renders it with the settings saved in the file.

![A slow push towards a house at blue hour, rendered from a .blend with its own settings](preview.webp)

Rendered on JANCTION Render on 2026-12-23 from [house_walkup.blend](house_walkup.blend) (0.4 MB). The size (1920x804), the frame rate
(25 fps), the range (1-125), the samples (96) and the look (AgX, Medium High Contrast) all come from the file.

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), paste:

> Render shot.blend with its own settings. First read the scene and tell me if anything is missing. Then test 10 frames, tell me
> the time and the price of the whole range, and wait for my OK.

No scene at hand? Try it with the example:

> Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/your-blend/house_walkup.blend

## Run it yourself

```shell
# what is in the file: engine, size, frame range, cameras, missing textures and links (no render)
uvx janction-render inspect shot.blend

# a picture of four moments, in seconds (a preview is 16:9 unless you give it the shape of your file)
uvx janction-render preview shot.blend --frames 1,42,84,125 --size 1920x804

# 10 frames with the final settings, then the time and the price of the rest, then it asks
uvx janction-render render shot.blend --scene-settings --output mp4 --test --wait
```

The 10 test frames are part of the final: they are not rendered or charged again. `--max-yen 200` refuses the job before it
starts if it could cost more than that.

## Measured

| | |
|---|---|
| Output | a 5-second MP4 (1920x804, 25 fps), Cycles, 96 samples, denoised |
| GPU time | 464.35 s (33.42 s for the 10-frame test + 430.93 s for the rest) |
| From submit to done | 126.7 s (and 35.0 s for the test before it) |
| Charged | 37 JPY |
| Previews before the final | 5, about 6.3 GPU-seconds each |
| Job id | `j_47a0ada736dd4c82` (delivery check: OK, 125/125 frames) |

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job record, in
[benchmark.json](benchmark.json). A heavier scene takes longer, which is what the 10-frame test is for. Prices can change:
https://render.janction.jp/pricing

## Before you send the file

- Pack the textures into it: File > External Data > Pack Resources.
- Linked `.blend` libraries next to the file are sent along. For a library in another folder, add `--asset-root FOLDER`.
- Bake simulations first. The cache folder next to the file is sent with it.
- The file opens in Blender 5.0, or in 5.2 or 5.3 when it was saved with a newer one. To keep an older version, ask your agent
  for `blender="4.5"` (or 4.2, 3.6); the MCP tools and the API take it.

## What stays yours, and what does not

Kept from the file: engine, size, samples, frame rate, frame range, denoising, transparent background, motion blur, compositor,
view transform, look, exposure and gamma.

Changed by the service, and listed in the answer before you pay:

- Frame step: every frame of the range is rendered.
- Samples set per view layer: one sample count is used for all of them.
- Keyframes on the sample count: removed, so every frame has the same samples.

## Make it yours

- "Render only frames 40 to 80 again, I fixed the lamp."
- "Give me EXR frames instead of the MP4, I grade it myself."
- "Same shot from the camera called Wide."
- "Render it vertical, 1080x1920, for Reels."

## Licence

MIT, like the rest of this repository. The example uses no outside textures, models or fonts;
[make_example.py](make_example.py) shows how it was made from the [architecture](../architecture/) recipe.
