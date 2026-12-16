# Every camera, every option: batch stills from your own .blend

For archviz and product work where one scene has many cameras (rooms, angles) and several options
(materials, day and night). Keep your .blend files and your pipeline; this sends them to JANCTION Render's
cloud GPUs and brings the images back.

```bash
pip install janction-render
python render_many.py house.blend                                  # every camera in the scene
python render_many.py option_a.blend option_b.blend --max-yen 2000  # two design options, with a budget
python render_many.py house_day.blend house_night.blend --yes        # day and night, no prompt
```

- Each .blend is uploaded once. Up to 8 cameras share one job, and 4 jobs run at a time.
- Images are saved as `renders/<file name>/<camera name>.png` (the file's own format), one per camera.
- The whole batch is estimated before anything starts; `--max-yen` stops it if the total is higher.
- Running the same command again resumes: saved cameras are skipped, jobs already sent are not rendered or charged twice.
- If the balance runs out, it stops and prints the top-up link. Nothing is paid or switched on for you.
- Each image keeps the file's own resolution, samples, engine and color management (`--service-settings` uses the
  service defaults instead).

## Renderset and Photographer

Both add-ons already write one .blend per view, which is exactly what this script takes.

- Renderset: run its `renderset_split_by_context.py` (see Renderset's "Headless Rendering" docs), which saves one
  `.blend` per checked render context, then:
  `python render_many.py house_*.blend --active-camera`
- Photographer: Render Queue, Export Render Files saves one `.blend` per camera in the renderfiles folder, then:
  `python render_many.py renderfiles/*.blend --active-camera`

Pack external files into the .blend first (File > External Data > Pack Resources) so textures travel with it.

From an AI agent (Claude Code, Codex, Cursor), ask: "render every camera in house.blend with
examples/batch-stills/render_many.py, budget 2000 yen". Over MCP, `render_final(scene_path=..., cameras=[...])`
does the same for up to 8 cameras per call.

Price: 0.1 JPY per GPU-second (see https://render.janction.jp/pricing).
