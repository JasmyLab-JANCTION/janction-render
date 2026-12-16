# Prompts: Modern house at blue hour

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/architecture/scene.py
```

Then, when the preview looks right:

```text
Tell me the time and price of a 1920x1080 final and wait for my OK.
```

## 2. Let the agent build its own version

```text
Build a modern two-storey house in Blender: large glass walls, a flat roof, a pool in front, a garden with trees, and warm light inside. Time of day: blue hour, just after sunset. Make every shape and material in the script, with no downloaded assets. Render a preview with janction-render, fix what the preview's verdict reports, and preview again if needed. Then tell me the time and price of a 1920x1080 final and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 5 preview rounds; point the agent at it when you want this exact look.

## 3. Change it

```text
Make it midday with a clear sky and hard shadows.
Move the camera to the garden side, at eye level.
Add a 4-second slow push-in towards the living room and render it as an MP4.
Swap the pool for a timber deck with two chairs.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
