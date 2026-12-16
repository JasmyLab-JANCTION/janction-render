# Add cloud rendering to your tool

For people who build a Blender add-on, an MCP server, an AI skill, a ComfyUI node, an automation template
or a 3D generator, and want their users to render on GPUs they do not have. Your users keep their own
JANCTION Render key and pay for their own GPU time; you write no billing code.

`minimal.py` in this folder is the whole flow in about 120 lines of standard-library Python. It was run
against the production service on 2026-12-16: a preview of `samples/cube_scene.py` (2.46 GPU seconds,
free) and a 24-frame final (about 11 JPY from credit, 24 of 24 frames, a 1920x1080 24 fps MP4).

```
python minimal.py scene.blend --tool your-tool                     # free preview of frame 1
python minimal.py scene.blend --tool your-tool --final 1-48        # prints time and price, renders nothing
python minimal.py scene.blend --tool your-tool --final 1-48 --yes  # the user agreed: render and download
```

## Pick the way in

| Your tool | Way in | Tag it |
|---|---|---|
| An AI agent, skill or MCP client | the remote MCP server `https://render.janction.jp/mcp` | `https://render.janction.jp/mcp?src=your-tool` |
| A script, add-on or app | the REST API (`minimal.py`, or `../jr_submit.py` for uploads with textures, waiting and downloads) | `X-Client: your-tool` header, and `"source": "your-tool"` when you create a key |
| A terminal workflow | the CLI: `uvx janction-render render scene.blend --wait` | not needed |

The tag (3 to 40 lowercase letters, digits and dashes) is how JANCTION Render counts the users who came
through your tool. It is stored once per key and never changes price, limits or behaviour.

## The flow your integration should keep

1. Key: the end user's own key. `JANCTION_RENDER_API_KEY`, or `POST /v1/keys` (no sign-up; new keys start
   with free GPU time). Never ship a key in your code, a public repository, a share link or a log.
2. Upload: `POST /v1/files` (multipart), then `POST /v1/files/{scene_id}/assets` for textures the scene
   references. `GET /v1/files/lookup?sha256=` avoids sending the same bytes twice.
3. Preview: `POST /v1/jobs` with `kind: "preview"`. Previews are free up to a daily GPU allowance.
4. Estimate: `POST /v1/estimate` with the same body as the final job. Show the user `human` (wait) and
   `pricing.en` or `pricing.ja` (price). `pricing.requires_user_confirmation` is true when money is involved;
   `decision.can_execute` false means something must happen first (`decision.required_actions`).
5. Final: only after the user agrees. Send the job with the `estimate_id` from step 4; it holds the agreed
   ceiling for an hour.
6. Wait: `GET /v1/jobs/{job_id}` until `status` is `done`, `failed` or `canceled` (`progress`, `eta`).
7. Download: the `artifacts` of the job (`frame_####.png`, `output.mp4`, `report.json`). Results are kept for
   a limited time (`retention` in the estimate).
8. Failures: `failure.code`, `failure.recommended_action` and `failure.retryable` tell your user what to
   change. When `retryable` is false, sending the same input again fails the same way.

## What to tell your users

- Prices, free time and limits come from https://render.janction.jp/v1/pricing (machine-readable) and
  https://render.janction.jp/pricing. Link there instead of copying numbers, which change.
- Finals are charged only after the user starts them, up to the agreed estimate. Previews use the free daily
  allowance first; `/v1/pricing` says what happens beyond it.
- When local rendering is faster (one still on a machine with a recent NVIDIA GPU), say so.

## Talk to us

Open an issue or write through https://render.janction.jp/support with the name of your tool. If your
integration needs something the API does not do, tell us what it is before building around it.
