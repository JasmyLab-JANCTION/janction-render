# Prompts: 20 products, 100 images, one command

## 1. You have .blend files with cameras in them

In an agent that can run commands (Claude Code, Codex, Gemini CLI, Cursor):

```text
Render every camera in every .blend in blends/ with examples/batch-stills/render_many.py from https://github.com/JasmyLab-JANCTION/janction-render. Tell me the total price first and stop if it is over 300 JPY. When it is done, count the images and show me a contact sheet.
```

## 2. You have 3D models (.glb, .gltf)

```text
Put every model in models/ into the same studio with recipes/batch-stills/studio.py (Blender runs without a window), show me a preview of three of them, and wait for my OK. Then render every camera of every file with examples/batch-stills/render_many.py, 300 JPY at most.
```

## 3. No Blender on this computer

```text
Make four studio shots of chair.glb on a plain background.
```

This one needs no script: the service has a preset for it, and it works from a chat app too.

## 4. Change the look of the whole catalogue

```text
Make the backdrop light blue and render everything again.
Add a close-up camera on the front left leg of every product.
Make them 2000x2000 with a transparent background.
```

## What a good run looks like

1. The agent previews a few products before it renders all of them, and shows you the pictures.
2. It tells you the number of images and the total price, and waits for your OK (or keeps to the limit you gave).
3. It runs the batch once. If something stops, it runs the same command again: finished images are skipped and nothing is charged twice.
4. It counts the images on disk, and says so if one is missing.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
