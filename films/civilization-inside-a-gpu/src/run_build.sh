#!/bin/bash
# run_build.sh core|hall|stills.. <file.blend or -> [preview=job.json]        BLENDER = path of Blender 5.2, when it is not on the PATH
cd "$(dirname "$0")"; set -o pipefail
"${BLENDER:-blender}" -b --factory-startup -P build.py -- "$@" 2>&1 | grep -E "LOOK|BUILD|SAVED|rror|Traceback|File|line |city:|hall:|no OptiX" | grep -v HIP
