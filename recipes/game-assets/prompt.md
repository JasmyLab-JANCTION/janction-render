# Prompts: Isometric dungeon treasure room

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/game-assets/scene.py
```

Then, when the preview looks right:

```text
Tell me the time and price of a 1920x1080 final and wait for my OK.
```

## 2. Let the agent build its own version

```text
Build an isometric low-poly diorama in Blender for a game: a dungeon treasure room on a square base, stone block walls on two sides, a floor of worn slabs, an open treasure chest full of coins and gems, two wall torches, barrels, crates, a table with three glowing potions, a sword in a stone, a shield, a banner and a few glowing mushrooms. Orthographic camera, cool moonlight from the open side and warm torch light inside. Make everything in the script, with no downloaded assets. Render a preview with janction-render, fix what the verdict reports, show me the picture, then give me the time and price of a 1920x1080 final and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 2 preview rounds; point the agent at it when you want this exact look.

## 3. Change it

```text
Render each prop on its own with a transparent background, as a sprite sheet.
Make a daytime forest camp in the same style.
Add a slow 360-degree orbit of the diorama as an MP4.
Give me a clay render and a wireframe render of the same view.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
