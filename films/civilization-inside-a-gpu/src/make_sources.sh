#!/bin/bash
# make_sources.sh: draws the two small pictures that the scenes need, on this computer. Run it once, and again after a change of the card or the city.
#   1. the card from above, as the roofs of the city show it   -> assets/source_top546.exr  -> assets/picture.npy
#   2. the city from above, for the eyes of the other cards    -> assets/source_citytop.exr -> assets/citytop.npy
# The second picture shows the roofs with the first one on them, that is why they are drawn one after the other.
cd "$(dirname "$0")"; set -e
mkdir -p ../assets
A=$(cd ../assets && pwd); if command -v cygpath > /dev/null; then A=$(cygpath -m "$A"); fi
draw() {   # view.. : one frame of the film's scene from another camera
  echo "{\"out\": \"$A\", \"w\": 960, \"spp\": 64, \"blur\": false, \"views\": [$1]}" > "$A/view.json"
  ./run_build.sh core - preview="$A/view.json"; rm "$A/view.json"
}
draw '{"name": "source_top546", "f": 546, "cam": [0, 0, 259.2], "tgt": [0, 0, 0], "lens": 24.3, "exr": 1}'
./bpy_python.sh picture.py roofs ../assets/source_top546.exr
draw '{"name": "source_citytop", "f": 440, "cam": [0, 0, 38], "tgt": [0, 0, 0], "ortho": 52, "size": [960, 960], "exr": 1, "hide": ["fan_main"]}'
./bpy_python.sh picture.py citytop ../assets/source_citytop.exr
