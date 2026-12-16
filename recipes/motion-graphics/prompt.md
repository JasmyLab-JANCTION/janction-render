# Prompts: Liquid blobs loop

## 1. Render this recipe as it is

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/motion-graphics/scene.py
```

Then, when the preview looks right:

```text
Test 10 frames, then tell me the time and price of the whole 1280x720 MP4 and wait for my OK.
```

## 2. Let the agent build its own version

```text
Make a looping motion graphic in Blender: glossy liquid drops that merge into one shape and split again, in pearl colours that shift from pink to violet to cyan, on a soft pastel background, with a few small beads drifting around. 96 frames at 24 fps, and the last frame must flow into the first with no jump. Use metaballs. Make everything in the script, with no downloaded assets. Preview four frames with janction-render, fix what the verdict reports, then test 10 frames, tell me the time and price of the whole 1280x720 MP4 and wait for my OK.
```

An agent writes a different script every time, so the picture will not match this recipe exactly. The `scene.py` here is the
version kept after 1 preview round; point the agent at it when you want this exact look.

## 3. Change it

```text
Use my brand colours: #0b5fff and #ff5c39.
Make a vertical 1080x1920 version for a phone background.
Slow it to an 8-second loop for a website hero section and give me an MP4 and a WebM.
Put my logo text in the middle and let the liquid move behind it.
```

## What a good run looks like

1. The agent calls `render_preview` and shows the picture with the verdict (too dark, blown out, object out of frame ...).
2. It fixes what the verdict reports and previews again.
3. It tells you the time and the price of the final, and waits for your OK.
4. It calls `render_final`, then reports the real job id, checks that the status is `done`, and gives you the files.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
