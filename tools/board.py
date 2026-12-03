#!/usr/bin/env python3
"""board.py <project_dir>  -> <project>/board.jpg: one real frame per moment and beat (HyperFrames snapshot),
labelled with time and words, tiled 5 across. Show it and wait for a yes before rendering."""
import glob, json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

proj = os.path.abspath(sys.argv[1])
P = json.load(open(os.path.join(proj, "plan.json")))
full = json.load(open(os.path.join(proj, "build_report.json")))["full"]   # run build.py first
shots = [(f, m["text"]) for f, m in zip(full, P["moments"])] + \
        [(b["t"] + b["d"] * 0.6, b["beat"].upper()) for b in P.get("beats", [])]
shots.sort()
snap = os.path.join(proj, ".hyperframes", "artifacts", "snapshots")
subprocess.run(["npx", "--yes", "hyperframes", "snapshot", "--at", ",".join(f"{t:.2f}" for t, _ in shots)],
               cwd=proj, check=True)
run = max(glob.glob(os.path.join(snap, "*", "")), key=os.path.getmtime)   # each snapshot run gets its own folder
import re
got = {float(re.search(r"at-([\d.]+)s", f).group(1)): f for f in glob.glob(os.path.join(run, "frame-*.png"))}
files = [got[min(got, key=lambda g: abs(g - round(t, 2)))] for t, _ in shots]   # snapshot also adds a closing frame
tw, th, cols = 270, 480, 5
rows = (len(files) + cols - 1) // cols
board = Image.new("RGB", (cols * tw, rows * (th + 44)), "#111")
d = ImageDraw.Draw(board)
try:
    font = ImageFont.truetype(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts", "unbounded-900.woff2"), 18)
except OSError:   # FreeType built without WOFF2
    font = ImageFont.load_default()
for i, (f, (t, label)) in enumerate(zip(files, shots)):
    x, y = (i % cols) * tw, (i // cols) * (th + 44)
    board.paste(Image.open(f).convert("RGB").resize((tw, th)), (x, y))
    d.text((x + 8, y + th + 6), f"{t:.1f}s {label}"[:22], fill="#eee", font=font)
board.save(os.path.join(proj, "board.jpg"), quality=88)
print("board ->", os.path.join(proj, "board.jpg"))
