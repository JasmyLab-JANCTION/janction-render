# janction-render (npm)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-jasmylab-janction-janction-render-04739d81/badge.svg)](https://www.tensorblock.co/mcp/servers/github-jasmylab-janction-janction-render-04739d81)

Blender scenes and 3D models (GLB, FBX, USD, OBJ, STL) rendered on cloud GPUs from Claude Desktop and other stdio-only MCP clients: product shots, 360-degree turntables, animations and stills. No local GPU or Blender; free to start. One command connects the client to **JANCTION Render**: a preview in seconds with a critic verdict and fix code, then the final frames or an MP4. The same service as the Python package `janction-render` on PyPI and the remote MCP endpoint `https://render.janction.jp/mcp`.

```
npx -y janction-render
```

<!-- terms:npm_consent_en -->
The first tool call opens a consent page that creates a free key: 100 JPY of GPU time with no card, 400 JPY more after saving a card on a page that charges nothing, then 0.1 JPY per GPU-second (previews stay free up to 2 GPU-minutes a day). Details: https://render.janction.jp/pricing
<!-- /terms:npm_consent_en -->

## Add it to your client

Claude Desktop, Cursor, Windsurf, Cline and other stdio clients (`mcpServers` in the config):

```json
{
  "mcpServers": {
    "janction-render": { "command": "npx", "args": ["-y", "janction-render"] }
  }
}
```

Claude Code:

```
claude mcp add janction-render -- npx -y janction-render
```

Clients that speak Streamable HTTP with OAuth (Claude.ai, ChatGPT, Codex, Cursor) do not need this package: give them `https://render.janction.jp/mcp` directly.

## Render from a terminal

Agents that can run shell commands but have no MCP, Python or uv can render with Node 18+ alone:

```
npx -y janction-render key                       # create a free key (no sign-up); prints only its prefix
npx -y janction-render try                       # render a sample scene and print the image link
npx -y janction-render preview scene.blend       # a fast preview; a .blend, a bpy script, a 3D file or an https link
npx -y janction-render final scene.blend --frames 1-24 [--max-yen 100]
npx -y janction-render final model.glb --preset turntable    # or product | animation
npx -y janction-render status <job_id>
npx -y janction-render download <job_id> --out renders
```

Add `--json` to any of them for machine-readable output (progress goes to stderr). Local files are uploaded first (large ones in parts that resume). `final` returns the job id at once; add `--wait` to wait and download. The key is saved in `~/.janction-render.json`, shared with the Python CLI; a key already saved there is never replaced. Exit codes: 0 ok, 1 job failed or not done, 2 error, 3 payment required (the checkout link is printed), 4 quota.

## Options

| | |
|---|---|
| `--key jr_...` | use an API key instead of OAuth (also `JANCTION_RENDER_API_KEY`); the key is passed through a temporary file, never on the command line of the bridge |
| `--url <url>` | another endpoint (default `https://render.janction.jp/mcp?src=npm`) |
| `--local` | run the Python stdio server through `uv` instead of the remote bridge; it sends local `.blend` / 3D files and saves results under `~/janction-render/<job_id>` |
| `-- <args>` | passed to `mcp-remote` (for example `--transport sse-only`) |

## What the tools do

<!-- terms:npm_tools_en -->
`render_preview` (an image in seconds plus a critic verdict), `render_estimate`, `render_final` (frames or MP4, up to 3,000 frames per instruction run as parts of 240 under one job id; 1080p on free time, 4K on prepaid credit), `render_status`, `render_download`, `scene_info`, `asset_search` (CC0 models, textures and HDRIs from Poly Haven), `billing`, `render_share`. `preset='product' | 'turntable' | 'animation'` fills the camera, light, backdrop, frames and output for a purpose.
<!-- /terms:npm_tools_en -->

<!-- terms:npm_retention_en -->
Scenes are a `.blend`, a bpy script (Blender 5.0 API) or a 3D file (glTF/GLB, FBX, USD, OBJ, STL, PLY, Alembic). Files are deleted 24 hours after last use (7 days, normally, for keys that have paid 500 JPY or more in total) and never used for training.
<!-- /terms:npm_retention_en -->

## Links

- Site and guides: https://render.janction.jp
- Agent-readable summary: https://render.janction.jp/llms.txt
- Source: https://github.com/JasmyLab-JANCTION/janction-render (this launcher lives in `npm/`)
- Operated by JasmyLab Inc.
