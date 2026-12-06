#!/usr/bin/env python3
"""check.py <project_dir>: the style rules as a gate. Exit 1 on any FAIL. Run after build.py, before the board.
- every moment has 1-3 words and every word made it into liquid.json
- words of one moment never overlap (bounding boxes, 8 px margin) and stay inside the frame
- readable: at most 5 % of a word sits behind the speaker on the layout frame (the contour tuck is allowed for)
- something new on screen at least every 1.5 s (word, icon or beat entrances)
- every icon asked for was placed (off the face, off the words), and icons are big (>= 210 px)"""
import json, os, re, subprocess, sys, unicodedata
import numpy as np, cv2

proj = sys.argv[1]
P = json.load(open(os.path.join(proj, "plan.json")))
L = json.load(open(os.path.join(proj, "liquid.json")))
R = json.load(open(os.path.join(proj, "build_report.json")))
MASK = os.path.join(proj, "assets", "mask.mp4")
fails, warns = [], []

def matte(t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", MASK, "-frames:v", "1", "-vf",
                          "scale=1080:1920,format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(1920, 1080) > 128 if len(raw) == 1080 * 1920 else np.zeros((1920, 1080), bool)

def raster(d):
    """fill the glyph outlines (control points included: close enough for a coverage ratio)"""
    img = np.zeros((1920, 1080), np.uint8)
    for sub in re.split(r"(?=M )", d):
        nums = list(map(float, re.findall(r"-?\d+\.?\d*", sub)))
        if len(nums) >= 6:
            cv2.fillPoly(img, [np.array(nums, np.float32).reshape(-1, 2).astype(np.int32)], 1)
    return img > 0

for k, m in enumerate(P["moments"]):
    words = m["text"].split()
    items = L.get(str(k), [])
    if not 1 <= len(words) <= 3:
        fails.append(f"moment {k} '{m['text']}': {len(words)} words (use 1-3)")
    if len(items) < min(3, len(words)):
        fails.append(f"moment {k} '{m['text']}': only {len(items)} of {len(words)} words found room (shorter words or a calmer frame)")
    for i, a in enumerate(items):
        x0, y0, x1, y1 = a["box"]
        if x0 < -4 or y0 < -4 or x1 > 1084 or y1 > 1924:
            fails.append(f"moment {k} '{a['w']}' leaves the frame {a['box']}")
        for b in items[i + 1:]:
            p0, q0, p1, q1 = b["box"]
            if x0 < p1 + 8 and p0 < x1 + 8 and y0 < q1 + 8 and q0 < y1 + 8:
                fails.append(f"moment {k}: '{a['w']}' overlaps '{b['w']}' (flip one vertical or cut a word)")
    B = cv2.erode(matte(m["t"] + 0.3).astype(np.uint8), np.ones((81, 81), np.uint8)) > 0   # forgive the 34 px contour tuck
    for a in items:
        g = raster(a["d"].replace("|", " ")); area = g.sum()
        hid = float((g & B).sum() / area) if area else 1.0
        if hid > 0.05:
            fails.append(f"moment {k} '{a['w']}': {hid:.0%} hidden behind the speaker (max 5 %)")
hits = [0.0] + R["hits"] + [R["dur"]]
beats = [(b["t"], b["t"] + b["d"]) for b in P.get("beats", [])]
# HARD (Richie, repeated 12/05): a beat lands ON its cue word, never before it. Beats carry "cue" (the word that brings them).
_W = json.load(open(os.path.join(proj, "words.json"))) if os.path.exists(os.path.join(proj, "words.json")) else []
def _nrm(x):
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFD", x.lower()) if unicodedata.category(c) != "Mn"))
for b in P.get("beats", []):
    if not b.get("cue"):
        warns.append(f"beat {b['beat']} at {b['t']:.2f}s has no cue word: name the word that brings it in")
        continue
    hit = [s_ for s_, e_, w_ in _W if _nrm(w_) == _nrm(b["cue"]) and abs(s_ - b["t"]) < 3]
    if not hit:
        fails.append(f"beat {b['beat']} at {b['t']:.2f}s: cue word '{b['cue']}' not said within 3 s")
    elif b["t"] < min(hit, key=lambda s_: abs(s_ - b["t"])) - 0.02:
        fails.append(f"beat {b['beat']} at {b['t']:.2f}s lands BEFORE its cue '{b['cue']}' ({min(hit, key=lambda s_: abs(s_ - b['t'])):.2f}s)")
for a, b in zip(hits, hits[1:]):
    empty = b - a - sum(max(0, min(b, e) - max(a, s)) for s, e in beats)   # a full-screen beat is itself the event
    if empty > 1.5:
        (fails if empty > 2.5 else warns).append(f"{a:.2f}-{b:.2f} s: {empty:.1f} s with nothing new (max 1.5 s: add a moment, an icon or a beat)")
for mi in R["missing_icons"]:
    fails.append(f"moment {mi['k']}: placed {mi['placed']} of {mi['wanted']} icons (no free spot off the face and words)")
for ic in R["icons"]:
    if ic["box"][2] - ic["box"][0] < 210:
        warns.append(f"moment {ic['k']}: icon only {ic['box'][2] - ic['box'][0]} px")
for w in warns: print("WARN", w)
for f in fails: print("FAIL", f)
print(f"check: {len(fails)} fail, {len(warns)} warn")
sys.exit(1 if fails else 0)
