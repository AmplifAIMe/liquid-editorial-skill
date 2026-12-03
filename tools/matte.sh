#!/bin/zsh
# matte.sh <plate.mp4> <project_dir>
# -> <project>/assets/plate.mp4 (1080x1920), assets/mask.mp4 (stabilized person matte, used for the layout),
#    assets/cutout.webm (speaker cut-out, VP9 + alpha, drawn over the words).
# The cut-out comes from the RAW soft segmask matte, stabilized, then eroded ~2 px. A cleaned / hard (binarized)
# matte drops blurred shoulders and hands, and the words then show over the speaker. Bring your own matte with MASK=<file>.
set -e
T=${0:A:h}; P=${2:A}; A=$P/assets; mkdir -p $A
WH=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 $1)
if [ "$WH" = "1080,1920" ]; then cp -c $1 $A/plate.mp4 2>/dev/null || cp $1 $A/plate.mp4
else
  echo "plate is $WH: scaling/cropping to 1080x1920"
  ffmpeg -v error -y -i $1 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" -c:v libx264 -crf 14 -c:a copy $A/plate.mp4
fi
RAW=${MASK:-$A/.mask_raw.mp4}
if [ -z "$MASK" ] && [ ! -s $RAW ]; then ~/.cache/liquid-editorial/bin/segmask $A/plate.mp4 $RAW accurate gpu | tail -1; fi
python3 $T/stabilize_mask.py $A/plate.mp4 $RAW $A/mask.mp4
ffmpeg -v error -y -i $A/plate.mp4 -i $A/mask.mp4 -filter_complex \
  "[1]format=gray,erosion,erosion,gblur=sigma=1.5[m];[0][m]alphamerge" -an \
  -c:v libvpx-vp9 -pix_fmt yuva420p -b:v 0 -crf 14 -deadline realtime -cpu-used 6 -row-mt 1 -auto-alt-ref 0 $A/cutout.webm
echo "ok: $A/plate.mp4 $A/mask.mp4 $A/cutout.webm"
