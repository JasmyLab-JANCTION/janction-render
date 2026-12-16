# Prompts: Sunlit living room

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/interior/scene.py
```

Then, when the preview looks right:

```text
Tell me the time and price of a 1920x1080 final and wait for my OK.
```

## 2. Let the agent build its own version

```text
Build a living room in Blender for an interior visualisation: an oak plank floor, a window wall with sheer curtains, a sofa, an armchair, a rug, a low table, shelves with books, a floor lamp and a plant. Late afternoon sun comes through the window and leaves dappled light on the wall. Make everything in the script, with no downloaded assets. Render a preview with janction-render, fix what the verdict reports, show me the picture, then give me the time and price of a 1920x1080 final and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 4 preview rounds; point the agent at it when you want this exact look.

## 3. Change it

```text
Make it an overcast morning: soft light, no direct sun.
Change the armchair to dark green velvet.
Give me three camera angles of the same room as three stills.
Turn it into a bedroom of the same size.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
