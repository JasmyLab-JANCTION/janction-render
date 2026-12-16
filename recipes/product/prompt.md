# Prompts: Perfume bottle hero shot

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/product/scene.py
```

Then, when the preview looks right:

```text
Tell me the time and price of a 1920x1080 final and wait for my OK.
```

## 2. Let the agent build its own version

```text
Make an advertising still of a perfume bottle in Blender: a square glass bottle with amber liquid inside, a faceted gold cap and a dark label with gold text. Put it on a round black podium, with a warm glowing disc behind it, a few gold spheres, and strip lights that draw bright edges on the glass. 85 mm lens, shallow depth of field. Make everything in the script, with no downloaded assets. Render a preview with janction-render, fix what the verdict reports, show me the picture, then give me the time and price of a 1920x1080 final and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 2 preview rounds; point the agent at it when you want this exact look.

## 3. Change it

```text
Change the liquid to pale pink and the metal to silver.
Render it with a transparent background for a web page.
Make a vertical 1080x1920 version for a story ad.
Add a slow 360-degree turn and render it as an MP4.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
