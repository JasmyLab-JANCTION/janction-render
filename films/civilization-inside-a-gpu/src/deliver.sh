#!/bin/bash
# deliver.sh parts_dir sound.wav name: joins the graded parts, adds the sound, writes the master and two MP4 versions.
#   ../master/<name>_master_4K_ProRes422HQ.mov     ProRes 422 HQ, 10 bit, uncompressed sound
#   ../deliver/<name>_4K.mp4                       H.264, for playback everywhere
#   ../deliver/<name>_1080p.mp4                    at most 24 Mbit/s, for posts. SKIP=8 starts it 8 frames later, so that it does not open on black
# The encodes run one after another because each already uses all processor cores.
set -e
P=$1; WAV=$2; NAME=$3; K=${SKIP:-0}
OUT=../deliver; mkdir -p $OUT ../master
ls $P/part_*.mov | sort | while read f; do echo "file '$(basename $f)'"; done > $P/list.txt
TAG="-color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv"
SRC=../master/${NAME}_master_4K_ProRes422HQ.mov
F="ffmpeg -hide_banner -loglevel error -y"
$F -f concat -safe 0 -i $P/list.txt -i $WAV -map 0:v -map 1:a -c:v copy -c:a pcm_s24le -movflags +faststart $SRC          # the parts are copied bit by bit
$F -i $SRC -vf "format=yuv420p10le,zscale=dither=error_diffusion,format=yuv420p" -c:v libx264 -preset slow -crf 15 -profile:v high -level 5.2 \
  -x264-params "aq-mode=3:aq-strength=0.8:deblock=-1,-1:keyint=48:bframes=5" $TAG -c:a aac -b:a 320k -ar 48000 -movflags +faststart $OUT/${NAME}_4K.mp4
AF=anull; [ $K -gt 0 ] && AF="atrim=start_sample=$((K * 2000)),asetpts=PTS-STARTPTS,afade=t=in:d=0.02"
$F -i $SRC -af "$AF" -vf "trim=start_frame=$K,setpts=PTS-STARTPTS,zscale=w=1920:h=1080:filter=lanczos:dither=error_diffusion,format=yuv420p" \
  -c:v libx264 -preset slow -crf 14 -maxrate 24M -bufsize 32M -profile:v high -level 4.2 -x264-params "aq-mode=3:aq-strength=0.9:deblock=-1,-1:keyint=48" $TAG \
  -c:a aac -b:a 256k -ar 48000 -movflags +faststart $OUT/${NAME}_1080p.mp4
ls -la $OUT/${NAME}* | awk '{printf "%.1f MB  %s\n", $5/1e6, $9}'
