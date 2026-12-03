#!/bin/zsh
# make_sfx.sh <dir>: synthesizes the license-free default SFX (pop, thud, whoosh, swipe, boom, riser) with ffmpeg.
# Swap in your own files with the same names if you have a library.
D=${1:-sfx}; mkdir -p $D
s() { [ -s $D/$1.wav ] || ffmpeg -v error -y -f lavfi -t $3 -i "aevalsrc=${2}:s=48000" -af "${4:-anull}" $D/$1.wav; }
s pop   "0.8*sin(2*PI*(500+2600*t)*t)*exp(-t*28)" 0.25
s thud  "0.9*sin(2*PI*(110-60*t)*t)*exp(-t*14)" 0.5
s whoosh "0.6*(random(0)*2-1)*sin(PI*t/0.6)" 0.6 "bandpass=f=1400:w=1800,volume=2"
s swipe "0.5*(random(0)*2-1)*sin(PI*t/0.35)" 0.35 "highpass=f=1800,volume=2"
s boom  "0.9*sin(2*PI*(70-30*t)*t)*exp(-t*4)+0.3*(random(0)*2-1)*exp(-t*9)" 1.0 "lowpass=f=900"
s riser "0.4*(random(0)*2-1)*(t/1.6)^2" 1.6 "highpass=f=600,volume=1.5"
ls $D
