#!/bin/zsh
# One-time setup: checks dependencies and compiles the Apple Vision person-matte helper (macOS).
B=~/.cache/liquid-editorial/bin; T=${0:A:h}; mkdir -p $B; ok=1
for c in ffmpeg ffprobe node npx python3; do command -v $c >/dev/null || { echo "missing: $c"; ok=0; }; done
python3 -c "import numpy, cv2, fontTools, PIL" 2>/dev/null || { echo "missing python packages: pip3 install numpy opencv-python fonttools brotli pillow"; ok=0; }
command -v whisper-cli >/dev/null || echo "optional: whisper-cli (brew install whisper-cpp) to transcribe; or bring your own words.json"
if [[ $(uname) == Darwin ]]; then
  [ -x $B/segmask ] || swiftc -O $T/segmask.swift -o $B/segmask || ok=0
  echo "segmask: $B/segmask"
else
  echo "not macOS: no segmask. Bring your own person matte video (white = person) and pass it to matte.sh as MASK=<file>."
fi
zsh $T/make_sfx.sh ~/.cache/liquid-editorial/sfx >/dev/null && echo "sfx: ~/.cache/liquid-editorial/sfx"
[ $ok = 1 ] && echo "setup ok" || { echo "setup incomplete"; exit 1; }
