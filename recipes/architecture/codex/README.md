# What Codex made from one prompt

![A modern house at blue hour, written by Codex and rendered on JANCTION Render](preview.webp)

On 2026-12-17 we gave Codex the prompt below, with JANCTION Render connected and nothing else. Codex wrote the Blender script,
looked at three previews, and came back with the time and the price of the final. This is its picture and its script, unedited.

## The prompt

```text
Build a modern two-storey house in Blender: large glass walls, a flat roof, a pool in front, a garden with trees, and warm light inside. Time of day: blue hour, just after sunset. Make every shape and material in the script, with no downloaded assets. Render a preview with janction-render, fix what the preview's verdict reports, and preview again if needed. Then tell me the time and price of a 1920x1080 final. I approve that final now if it costs 5 JPY or less: render it, check that the job status is done, and give me the job id and the download link.
```

## What happened

| | |
|---|---|
| Agent | Codex CLI 0.177.4 (`codex exec`), JANCTION Render plugin connected |
| From the prompt to a checked preview and a price | 4 min 6 s |
| Previews | 3 (3.62, 3.71, 4.46 GPU-seconds; verdict OK, 100/100 each) |
| Estimate for the final | about 10 seconds, 1 JPY |
| Final | 1920x1080, Cycles, 256 samples: 11.82 GPU-seconds, done 13 s after submit, charged 2 JPY |
| Job id | `j_789a9d8e4b924311` (status `done`, delivery check OK) |

One thing to know: in `codex exec` (no window to click in) Codex could not show its approval prompt for `render_final`, so
in the first run it stopped before the final and said so: "No final job started or charge was incurred." We ran the final as
a second step with `--approve-for-me`. In the Codex window you press Approve instead. Both prompts and every number are in
[run.json](run.json).

## Files

- [scene.py](scene.py): the script exactly as Codex sent it. It is terse, as agents write; the recipe's own
  [scene.py](../scene.py) is the readable one to start from.
- [run.json](run.json): prompts, job ids, GPU seconds, price.

Try it: connect Codex ([quick start](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)) and paste the prompt. Your house will differ: an agent writes a new
script every time.
