# Prompts: Wristwatch 360-degree turntable

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/turntable/scene.py
```

Then, when the preview looks right:

```text
Test 10 frames, then tell me the time and price of the whole 1280x720 MP4 and wait for my OK.
```

## 2. Let the agent build its own version

```text
Model a wristwatch in Blender: a brushed steel case, a polished bezel, a dark blue dial with hour markers, three hands, a date window, a crown and a brown leather strap with stitching. Stand it on a round display stand in a studio and turn the stand one full turn in 96 frames at 24 fps, at constant speed, so the video loops with no jump. Make everything in the script, with no downloaded assets. Preview four frames with janction-render, fix what the verdict reports, then test 10 frames, tell me the time and price of the whole 1280x720 MP4 and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 2 preview rounds; point the agent at it when you want this exact look.

## 3. Change it

```text
Make the dial green and the strap black.
Render the same turn as a GIF for a product page.
Slow it down to 8 seconds and add a second light that sweeps across the glass.
Use my own model instead: render a turntable of model.glb.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
