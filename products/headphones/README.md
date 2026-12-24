# Headphones: every picture a product page needs, from one model

![The headphones come apart into their pads, drivers, circuit boards and shells, and close again](preview.webp)

Four stills, plus a 360-degree turn and an exploded view, each in landscape and vertical. One script builds the headphones, the
lights and the cameras. No model, image or font file is needed.

Claude (Opus 5.6, in Claude Code) wrote the scene. Every frame was rendered with Cycles on [JANCTION Render](https://render.janction.jp/?utm_source=github&utm_campaign=headphones).

| | |
|---|---|
| ![Three-quarter view](stills/hero.webp) | ![Front](stills/front.webp) |
| ![Side](stills/side.webp) | ![Detail of the ear cup](stills/detail.webp) |

## Ask your AI agent

With JANCTION Render connected ([Codex, ChatGPT, Claude and others](https://github.com/JasmyLab-JANCTION/janction-render#quick-start)), send `scene.py` and ask:

> Render the four stills from the cameras Hero, Front, Side and Detail at 1920x1080 with 256 samples.

> Render a 360-degree turn of it: 120 frames, elevation 11, distance 0.88, 1920x1080, 128 samples. Test 10 frames first and
> tell me the price. Then the same at 1080x1920.

> Render frames 201 to 344 from the camera Wide at 1920x1080, and from the camera Tall at 1080x1920.

## Run it yourself

```shell
pip install janction-render
python render_all.py stills       # four 1080p stills
python render_all.py turn         # 360 degrees: tests 10 frames, prints the price and stops
python render_all.py turn --yes   # the whole video
```

`turn-tall`, `open`, `open-tall` and `clay` are the other sets. A free key is made on first use.

## Measured

| | GPU time | From submit to done | Charged |
|---|---|---|---|
| Four stills, 1920x1080, 256 samples | 26.26 s | 16 s | 2 JPY |
| Clay picture, 1920x1080, 256 samples | 5.97 s | 7 s | 1 JPY |
| [360 degrees, 1920x1080, 120 frames](videos/turn_1920x1080.mp4) | 452.98 s | 2 min 23 s | 32 JPY |
| [360 degrees, 1080x1920, 120 frames](videos/turn_1080x1920.mp4) | 440.37 s | 4 min 42 s | 33 JPY |
| [Exploded view, 1920x1080, 144 frames](videos/open_1920x1080.mp4) | 422.78 s | 6 min 41 s | 36 JPY |
| [Exploded view, 1080x1920, 144 frames](videos/open_1080x1920.mp4) | 408.60 s | 8 min 28 s | 30 JPY |

The four videos were sent together and rendered one after another, so each time includes the wait for the ones before it: all
four were done 8 min 28 s after they were sent. They reuse the frames of the 10-frame tests (10 per turn, 20 per exploded
view), and the numbers here are for the other frames. The stills, the tests and the four videos together took 2,075
GPU-seconds and 153 JPY.

That leaves out what was thrown away: a first round of the stills and the tests, made before the last corrections to the model
(150 GPU-seconds, 14 JPY), and two other versions of the clay picture and two checks of `render_all.py` (37 GPU-seconds, 5 JPY).
With those and the clay picture, the whole piece came to 2,269 GPU-seconds and 173 JPY.

Before the finals there were 14 previews, 113 GPU-seconds, all inside the free daily preview time. The AI model's own usage and
the time spent on edits were not measured. The service's own record of each job, the tests included, is in
[benchmark.json](benchmark.json). Time on a GPU shared with other renders varies from run to run, and so does the charge. Prices
can change: [render.janction.jp/pricing](https://render.janction.jp/pricing?utm_source=github&utm_campaign=headphones)

## What is in the scene

- 247,878 triangles in 105 objects, all made in `scene.py` with bmesh
- The leather grain, the speaker cloth and the spun metal are procedural: noise, Voronoi and wave textures, and a radial tangent
- Drivers, circuit boards with parallel traces and a battery, seen only when the headphones open
- Frame 1 is the product at rest, so an orbit camera can circle it. Frames 201 to 344 open and close it, and the last
  frame leads back into the first
- Two key lights, two strips and a top light; one key and one strip stand behind the product, so a turn finds good light on
  every side

| | |
|---|---|
| ![Exploded view](stills/exploded.webp) | ![The same frame in grey clay](stills/clay.webp) |

## The same headphones at Christmas

| | |
|---|---|
| ![The headphones with a red bow on a stand in the snow, with presents and a tree of lights](stills/christmas_hero.webp) | ![The exploded view on a snowy night](stills/christmas_open.webp) |
| ![Detail of the ear cups in front of the tree](stills/christmas_detail.webp) | ![The exploded view, all in snow](stills/christmas_snow.webp) |

`christmas_tail.py` runs after `scene.py`. The headphones keep their shape and their materials and get a red bow; the set, the light and
the cameras are new. Claude wrote this part as code too: the snow, the stand, the presents, the baubles, the fir and the lights.

```shell
python render_all.py xmas-stills      # four 1080p stills
python render_all.py xmas-turn --yes  # the headphones turn once, 1920x1080
```

`xmas-turn-tall`, `xmas-open`, `xmas-open-tall` and `xmas-snow` are the other sets.

| | GPU time | Charged |
|---|---|---|
| Four stills, 1920x1080, 256 samples | 33.51 s | 3 JPY |
| The exploded view in snow, 1920x1080, 256 samples | 6.92 s | 1 JPY |
| 360 degrees, 1920x1080, 120 frames | 651.82 s | 44 JPY |
| 360 degrees, 1080x1920, 120 frames | 703.10 s | 43 JPY |
| Exploded view, 1920x1080, 144 frames | 555.28 s | 38 JPY |
| Exploded view, 1080x1920, 144 frames | 545.92 s | 40 JPY |
| The 10-frame tests of the four videos | 205.96 s | 15 JPY |
| 22 previews | 101.66 s | 22 JPY |
| A check of `render_all.py xmas-snow` | 6.32 s | 1 JPY |

That is everything rendered for the Christmas version: 2,810 GPU-seconds and 207 JPY. The free daily preview time was already used up
that day, so the previews were charged. The videos reuse the 10 frames of their tests.

## Licence

MIT. The letters L and R use Blender's own font.
