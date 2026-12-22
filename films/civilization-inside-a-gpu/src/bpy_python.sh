#!/bin/bash
# Blender's own Python, with its image and colour libraries (OpenImageIO, OpenColorIO).        BLENDER = path of Blender 5.2, when it is not on the PATH
B=$(command -v "${BLENDER:-blender}") || { echo "Blender 5.2 not found: set BLENDER to its path" >&2; exit 1; }
D=$(dirname "$B")
for p in "$D"/5.2/python/bin/python.exe "$D"/5.2/python/bin/python3* "$D"/../Resources/5.2/python/bin/python3*; do
  [ -x "$p" ] && exec "$p" "$@"
done
echo "no Python found beside $B" >&2; exit 1
