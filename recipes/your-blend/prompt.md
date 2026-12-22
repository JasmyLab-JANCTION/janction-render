# Prompts: your own .blend

## 1. Your file, with its own settings

Works in any AI app with JANCTION Render connected (Codex, ChatGPT, Claude, Claude Code, Gemini CLI and other MCP clients):

```text
Render shot.blend with its own settings. First read the scene and tell me if anything is missing. Then test 10 frames, tell me the time and the price of the whole range, and wait for my OK.
```

In a chat app without access to your disk, attach the file or ask the agent for an upload link.

To try the same flow with the example file:

```text
Render a preview of https://github.com/JasmyLab-JANCTION/janction-render/blob/main/recipes/your-blend/house_walkup.blend
```

Then, when the preview looks right:

```text
Test 10 frames with the settings saved in the file, then tell me the time and price of the whole MP4 and wait for my OK.
```

## 2. After the final

```text
Render only frames 40 to 80 again, I fixed the lamp.
Give me EXR frames instead of the MP4, I grade it myself.
Same shot from the camera called Wide.
Render it vertical, 1080x1920, for Reels.
```

## What a good run looks like

1. The agent calls `scene_info` and reports the real frame range, frame rate, size, engine, samples and camera, and any missing file.
2. It calls `render_preview` and shows the picture.
3. It renders 10 frames in a row with the final settings, and tells you the time and the price of the whole range.
4. It waits for your OK, calls `render_final`, then reports the real job id and checks that the status is `done`.
5. It checks the delivery: every frame present, none black or repeated, the size, the frame rate and the length as promised.

The [JANCTION Render skill](https://github.com/JasmyLab-JANCTION/janction-render/tree/main/skills/janction-render) teaches agents this flow.
