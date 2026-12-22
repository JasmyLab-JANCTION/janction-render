# 20 products, 100 images, one command

Twenty pieces of furniture, five angles each, in the same studio light: 100 square images from 20 `.blend` files.

![A contact sheet of 20 products from five angles each](preview.webp)

Rendered on JANCTION Render on 2026-12-23 with [render_many.py](../../examples/batch-stills/render_many.py): 1600x1600, Cycles,
128 samples. It took 257 seconds and 65 JPY.

## Ask your AI agent

In an agent that can run commands (Claude Code, Codex, Gemini CLI, Cursor), paste:

> Render every camera in every .blend in blends/ with examples/batch-stills/render_many.py from
> https://github.com/JasmyLab-JANCTION/janction-render. Tell me the total price first and stop if it is over 300 JPY. When it is
> done, count the images and show me a contact sheet.

More prompts, for models without a scene and for a computer without Blender: [prompt.md](prompt.md).

## Run it yourself

```shell
git clone https://github.com/JasmyLab-JANCTION/janction-render.git && cd janction-render
pip install janction-render

# 1. Only if you have models and no scenes: one studio .blend per .glb or .gltf (seconds, no GPU needed)
blender -b --factory-startup -P recipes/batch-stills/studio.py -- models/ blends/

# 2. Every camera of every file. It prints the number of images and the price, then asks.
python examples/batch-stills/render_many.py blends/*.blend --max-yen 300
```

You already have `.blend` files with cameras in them? Start at step 2. Images are saved as `renders/<file>/<camera>.png`, with
the size, the samples and the engine of each file.

No Blender on this computer? `uvx janction-render shots chair.glb` makes four studio shots straight from a model.

## Measured

| | |
|---|---|
| Output | 100 PNG stills (1600x1600), Cycles, 128 samples, denoised |
| GPU time | 873.3 s (8.7 s per image) |
| From the first job to the last image on disk | 257 s |
| Before that | 98 s to upload the 20 files and estimate the batch |
| Price it announced | about 120 JPY |
| Charged | 65 JPY |
| Jobs | 20, one per product, 4 at a time (their ids are in [benchmark.json](benchmark.json)) |

All 100 images were opened and checked: the right size, no two the same, none dark, nothing cut by the edge of the picture.

Measured on the public service with an NVIDIA RTX PRO 6000 Blackwell; the numbers are the service's own job records. Prices can
change: https://render.janction.jp/pricing

## If something stops

Run the same command again. Images already on disk are skipped, a job that was already sent is not rendered or charged twice, and
if the balance runs out it stops and prints the top-up link.

## How the studio works

[studio.py](studio.py) builds the same room around every model:

- The camera distance comes from the model's own size, so a stool and a sofa fill the picture the same way
- A round backdrop that curves up from the floor, so all five cameras see a clean background
- Three soft lights and a white sky, scaled to the model
- Khronos PBR Neutral, a view transform that keeps product colours close to the material

## Make it yours

- "Make the backdrop light blue and render everything again."
- "Add a close-up camera on the front left leg of every product."
- "Make them 2000x2000 with a transparent background."
- "Only the sofas, from the front, at 2880x2880."

## Licence and credits

MIT for the scripts and the prompts. The furniture in the pictures is from [Poly Haven](https://polyhaven.com/models), published
under CC0; the model files are not in this repository, and this project is not affiliated with Poly Haven. Models used:
ArmChair_01, brass_vase_02, ceramic_vase_01, ClassicConsole_01, ClassicNightstand_01, coffee_table_round_01,
folding_wooden_stool, GreenChair_01, metal_stool_01, mid_century_lounge_chair, modern_arm_chair_01, modern_coffee_table_01,
Ottoman_01, round_wooden_table_01, side_table_01, side_table_tall_01, sofa_02, sofa_03, vintage_wooden_drawer_01 and
wooden_display_shelves_01.
