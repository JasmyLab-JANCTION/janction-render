# CIVILIZATION INSIDE A GPU

> What if every GPU contained a civilization?

![A city on a graphics chip, under the fan that is its sky](images/key_visual.webp)

A CG short film of half a minute. The city on a graphics chip wakes up, computes a picture with its own rooftops, and the picture
turns out to be the card the city lives in.

**[Watch the film](https://x.com/JANCTION_Global/status/2135367750625427693)** (29 seconds) ·
**[How it was made](https://x.com/0xjasmy/status/2135372558874837420)** (53 seconds) ·
**[The write-up](https://dev.to/_903a3934b362f0afe2a8/a-4k-short-film-written-by-claude-code-in-blender-the-code-the-trick-and-the-bill-510n)** ([in Japanese](https://zenn.dev/renderjanction/articles/771a2a40d5e7aa)) ·
**[Put your own word on the roofs](#put-your-own-word-on-the-roofs)**

Claude (Opus 5.6, in Claude Code) wrote everything in `src/` from a written brief: shapes, materials, lights, camera moves,
finishing and sound. Nobody opened the Blender window. Nothing was imported either: no models, textures, HDRIs or sound samples.
All 648 CG frames were rendered with Cycles at 3840x2160 on [JANCTION Render](https://render.janction.jp). The end titles
are 2D and were drawn on a laptop.

## The roofs are a screen

![The same roofs from the side, on the way up, and from the middle of the fan](images/roofs.webp)

The lamps on the roofs are the pixels of one picture of 480 x 270. Seen from the side the picture is torn apart by the different
heights of the towers. From one single point, in the middle of the fan, it is whole. It starts as noise and converges the way a
path tracer does, and what appears is the card itself.

The picture shows exactly twelve times the width of the chip. When the camera has risen to twelve times the height, it sees the
real card framed just as the roofs showed it. The code is `picture_nodes()` in [`src/materials.py`](src/materials.py).

## Put your own word on the roofs

![HELLO WORLD, whole from one point above, torn on the way down, gone in the streets, converging on the way back up](images/hello_roofs.webp)

[`hello_roofs.py`](hello_roofs.py) is the same trick on its own: one file, no downloads. Change `WORD` and render it. The word is
whole in frame 1, then the camera dives between the towers and comes back up, and after 120 frames it starts again.

To try words first, open **[render.janction.jp/roofs](https://render.janction.jp/roofs)**. It draws a sketch of the city live: type,
move the pointer until the word tears, fly down to the streets. The word never leaves your browser. The page is one file without
libraries, [`roofs.html`](roofs.html), and it also works offline.

To render the real thing you need neither Blender nor a GPU. Paste this into an AI agent that has JANCTION Render
([setup](https://github.com/JasmyLab-JANCTION/janction-render#quick-start), about a minute):

> Take https://github.com/JasmyLab-JANCTION/janction-render/blob/main/films/civilization-inside-a-gpu/hello_roofs.py, put
> MY NAME on the roofs and render a preview.

Or in a terminal (needs [uv](https://docs.astral.sh/uv/)), from this folder:

```bash
uvx janction-render preview hello_roofs.py
uvx janction-render render hello_roofs.py --frames 1-120 --size 1280x720 --samples 64 --output mp4 --test --wait
```

Or in your own Blender, 5.0 or later:

```bash
blender -b -P hello_roofs.py -P ../../recipes/render_local.py -- --out hello.png
```

| Measured on 2026-12-23 | Time | GPU time | Charged |
|---|---|---|---|
| Preview, 1280x720 | 6 s | 3.4 s | 1 JPY |
| Still, 1920x1080, 128 samples | 13 s | 12.6 s | 1 JPY |
| The loop as MP4, 1280x720, 64 samples | 2 min 11 s with its ten-frame test | 330 s | 26 JPY |

A new key starts with free credit, so your first words cost nothing. Japanese, Chinese and Korean work too. The delivery check of
the loop asks you to look at frames 60 to 74, because they are much darker than the rest. That is the bottom of the dive.

## One scale

One unit is one millimetre. The city stands at true scale on a die of 32 x 18 mm, and the heatsink, the fans, the card and the
data hall follow in the same coordinates. The dive from the outside through the fan into the city is one camera move. So is the
way back, from the streets out into the hall.

## Every frame stands alone

Everything that moves is a function of time: the couriers, the blades, the wave of light, the noise on the roofs. There are no
simulation caches and no frame needs the one before it, so the frames can go to any number of GPUs in any order. The timeline is
in [`src/config.py`](src/config.py), and the sound reads the same file: its 8,060 clicks, one for each tower, run through the city
in the same wave that switches the windows on.

## A second look

![Three details before and after they were rebuilt](images/second_look.webp)

After the first full render Claude looked at the 4K frames at their original size and found three things that were wrong. The
heart of the tower was a flat hexagon, the lamp in the sky of the city was a blank white plate, and the great fan at the end of the
hall looked like a printed sign. It rebuilt them and rendered the 241 frames again in which they can be seen.

## Layer by layer

![One frame as wireframe, clay, districts, straight from the renderer, and finished](images/layers.webp)

![The light of one frame, one source more in every picture](images/light.webp)

## Build it

You need Blender 5.2, Python 3.12 with numpy, scipy, Pillow and opencv-python, and an ffmpeg with libx264, prores_ks and zscale.
It was made and tested on Windows 11 in Git Bash. Linux and macOS are untested. The letters are set in Bahnschrift, which
comes with Windows; `FILM_FONT=/path/to/font.ttf` picks another font.

```bash
cd films/civilization-inside-a-gpu/src
export BLENDER="/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"

./make_sources.sh                                # two small pictures the scenes need, half a minute with a GPU
./run_build.sh core ../blend/civ_core.blend      # frames 1-500, about ten seconds
./run_build.sh hall ../blend/civ_hall.blend      # frames 501-648
```

Have a look before you render anything big:

```bash
echo '{"out": "../look", "w": 960, "spp": 64, "frames": [33, 165, 345, 497]}' > ../look.json
./run_build.sh core - preview=../look.json
```

**Render.** The film was rendered with the MCP tool `render_final` of JANCTION Render and these arguments, once per scene:

```
render_final(scene_path="civ_core.blend", settings="scene", width=3840, height=2160, samples=128,
             frame_start=1, frame_end=500, output="exr", exr_codec="DWAA", exr_depth="half")
```

Your own GPU draws the same frames (46 to 53 seconds each on a laptop with an RTX 5070 Ti):

```bash
"$BLENDER" -b ../blend/civ_core.blend -o "$PWD/../renders/core/f_####" -F OPEN_EXR -s 1 -e 500 -a
"$BLENDER" -b ../blend/civ_hall.blend -o "$PWD/../renders/hall/f_####" -F OPEN_EXR -s 501 -e 648 -a
```

**Check, finish, join.**

```bash
./bpy_python.sh verify.py ../renders/core 1 500 8       # missing, black, broken, repeated frames
./bpy_python.sh verify.py ../renders/hall 501 648 8

python sound.py ../audio
python title.py ../titles 3840

export FFMPEG="$(cygpath -m "$(which ffmpeg)")"         # Git Bash; elsewhere "$(which ffmpeg)"
for i in 0 1 2 3 4 5 6 7; do
  ./bpy_python.sh movie.py ../renders/core,../renders/hall ../parts 1 714 $i/8 titles=../titles &
done; wait
SKIP=8 ./deliver.sh ../parts ../audio/civilization_mix_48k.wav CIVILIZATION_INSIDE_A_GPU
python probe.py ../deliver/CIVILIZATION_INSIDE_A_GPU_4K.mp4 714 3840 2160 24 27-27.2,29.3
```

The seeds are fixed, so a range can be rendered again later and still fits the frames around it.

## Measured

| | |
|---|---|
| Film | 648 CG frames and 66 title frames, 3840x2160, 24 fps, 29.75 s |
| Rendered for it | 889 frames, 241 of them for the second time |
| GPU time | 26,556 s (443 minutes), 29.9 s per frame |
| Charged | 1,729 JPY |
| With everything around it (tests, stills, clay and wireframe passes, short clips) | 38,982 GPU-seconds, 2,479 JPY |
| City | 8,060 towers from 67 prototypes, 871 bridges; 19,051,919 triangles in the scene, 952,107 stored |
| Data hall | 3,695 cards; 568,179,747 triangles in the scene, 1,129,371 stored |
| Settings | Cycles, 128 samples, adaptive threshold 0.01, OpenImageDenoise, EXR half float |

Measured on 2026-12-22 on the public service with a prepaid key ([`measured.json`](measured.json)). The rate is
0.1 JPY per GPU-second. When a GPU renders several jobs at the same moment, the time is divided between them
([charge rules](https://render.janction.jp/v1/charge-rules)); without that the film would have been 2,656 JPY. Prices can change:
https://render.janction.jp/pricing

Known weak spots: Claude could only measure the sound (loudness, peaks, timing), not listen to it. A few patterns repeat if you
look for them, above all the waves of the heatsink and the walls of cards.

## Files

| File | What it does |
|---|---|
| `config.py` | sizes, timeline, motion of the fan; picture and sound both read it |
| `build.py` | puts a scene together and saves it: `core`, `hall`, `stills`, `stills_key` .. |
| `arch.py`, `city.py`, `card.py`, `hall.py` | prototypes of the towers, the city, the graphics card, the data hall |
| `materials.py`, `stage.py`, `shots.py` | materials and the air, lamps and render settings, camera moves |
| `kit.py` | small helpers for meshes, shader nodes and keys |
| `stills.py`, `breakdown.py` | single pictures; clay, wireframe, districts and light passes |
| `grade.py`, `movie.py`, `prores.py`, `finish_stills.py` | glow, lens, colour and grain from linear EXR; ProRes parts |
| `title.py`, `sound.py` | letters that converge from noise; the sound, made from numbers only |
| `verify.py`, `probe.py`, `flicker.py`, `exposure.py`, `clearance.py`, `stats.py` | checks: frames, finished files, flicker, burnt-out areas, camera against geometry, counts |

## Licence

The code is under the MIT licence of this repository. The finished film, its pictures (also those in `images/`) and its sound are
© 2026 JasmyLab Inc. and are not part of that licence. The card and its engraving are invented; no real product or logo was copied.
