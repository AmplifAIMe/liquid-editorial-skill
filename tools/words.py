#!/usr/bin/env python3
"""words.py <plate.mp4> <project_dir> [lang]  -> <project>/words.json  [[start, end, "word"], ...]
Transcribes with whisper-cli, one word per segment. Model: $WHISPER_MODEL or the first ggml model found in
~/.cache/hyperframes/whisper/models. Already have word timings? Write words.json in that shape yourself."""
import glob, json, os, subprocess, sys

plate, proj = sys.argv[1], sys.argv[2]
lang = sys.argv[3] if len(sys.argv) > 3 else "auto"
model = os.environ.get("WHISPER_MODEL") or next(iter(sorted(glob.glob(os.path.expanduser(
    "~/.cache/hyperframes/whisper/models/ggml-*.bin")), key=lambda p: "large" not in p)), None)
if not model:
    sys.exit("no whisper model: set WHISPER_MODEL=/path/ggml-large-v3.bin")
wav = os.path.join(proj, ".audio16k.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", plate, "-ar", "16000", "-ac", "1", wav], check=True)
subprocess.run(["whisper-cli", "-m", model, "-l", lang, "-ml", "1", "-sow", "-oj", "-of", wav[:-4], wav],
               check=True, capture_output=True)
segs = json.load(open(wav[:-4] + ".json"))["transcription"]
words = [[s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, s["text"].strip()] for s in segs if s["text"].strip()]
json.dump(words, open(os.path.join(proj, "words.json"), "w"), ensure_ascii=False)
print(len(words), "words ->", os.path.join(proj, "words.json"))
