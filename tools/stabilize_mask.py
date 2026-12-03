#!/usr/bin/env python3
"""stabilize_mask.py <plate.mp4> <mask.mp4> <out_mask.mp4>
Once the matte edges are set they must stay fixed unless the speaker moves: the per-frame person matte breathes and flickers at the edges even when the speaker sits still, and text behind the
head shows every wobble. This holds the matte still when the speaker is still and follows when they move:

  mask_t = mask_{t-1} + w_t * (raw_t - mask_{t-1}),   w_t = clip((motion_t - M0) / M1, WMIN, 1)

motion_t = mean |plate_t - plate_{t-1}| inside the (grown) silhouette on a 270x480 copy. A camera cut (big change over
the whole frame) resets the hold (w = 1). Streams frames, so any length works. matte.sh alphamerges the result."""
import subprocess, sys
import numpy as np, cv2

plate, mask, out = sys.argv[1:4]
W, H = 1080, 1920
FPS = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                      "-of", "csv=p=0", plate], capture_output=True, text=True).stdout.strip() or "30000/1001"
M0, M1, WMIN, CUT = 0.8, 1.6, 0.07, 22.0   # follows fully from motion 2.4 up: no lag ghost when the speaker moves

def reader(path, w, h):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    n = w * h
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            return
        yield np.frombuffer(b, np.uint8).reshape(h, w)

pr, mr = reader(plate, 270, 480), reader(mask, W, H)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", FPS,
                        "-i", "-", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
prev_p, acc, held, n = None, None, 0, 0
for m in mr:
    p = next(pr, None)
    if p is None:
        break
    raw = m.astype(np.float32)
    if acc is None:
        acc, w = raw, 1.0
    else:
        small = cv2.resize(acc, (270, 480)) > 100
        region = cv2.dilate(small.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        d = np.abs(p.astype(np.float32) - prev_p.astype(np.float32))
        whole = float(d.mean())
        motion = float(d[region].mean()) if region.any() else whole
        w = 1.0 if whole > CUT else float(np.clip((motion - M0) / M1, WMIN, 1.0))
        acc = acc + w * (raw - acc)
    held += w < 0.3
    prev_p = p
    enc.stdin.write(np.clip(acc, 0, 255).astype(np.uint8).tobytes())
    n += 1
enc.stdin.close(); enc.wait()
print(f"stabilize_mask: {n} frames, held still on {held} ({100 * held / max(1, n):.0f} %) -> {out}")
