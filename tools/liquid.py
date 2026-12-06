#!/usr/bin/env python3
"""liquid.py <project_dir>  -> <project>/liquid.json
The liquid layout. For every moment in plan.json:
- each word appears ONCE, in its own open area around the speaker; words never overlap or run together
- one word: it takes the biggest open area (top band above the head, or a side column)
- 2-3 words: the longest goes vertical down the widest side column, the rest share the top band
- every glyph is warped point by point (fontTools) so its foot follows the speaker's contour, tucked TUCK px
  behind them (the cut-out hides that strip); tops sit on the frame edge
- red / cream alternate per word, fade 75 % -> 20 % toward the speaker with a colour ramp, no extrusion
Layout matte = the stabilized mask 0.3 s into the moment (one representative frame: a union over the whole hold eats
the open space; the per-frame cut-out still hides any letter the speaker moves over).
Moment options in plan.json: "band": true forces a single word into the top band."""
import json, os, re, subprocess, sys
import numpy as np
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
TOP, EDGE, WGAP, TUCK = 40, 16, 30, 34
# letters are glued: placed by their ink edges (no side bearings), touching edge to edge (C1086 12/05)
GAP = float(os.environ.get("LIQUID_GAP", "0"))
# letters of a word are joined with "|" in liquid.json so build.py can shade every other letter (C1086: a glued I vanished into the C)
RED = ("#ff3b3b", "#e01622", "#8e0912", "#4a040a")
CREAM = ("#ffffff", "#f1ece6", "#b9b2aa", "#7d766f")

class WarpPen(BasePen):
    def __init__(self, gs, f):
        super().__init__(gs); self.f = f; self.d = []
    def _p(self, pt):
        x, y = self.f(*pt); return f"{x:.1f} {y:.1f}"
    def _moveTo(self, p): self.d.append("M " + self._p(p))
    def _lineTo(self, p): self.d.append("L " + self._p(p))
    def _qCurveToOne(self, a, b): self.d.append("Q " + self._p(a) + " " + self._p(b))
    def _curveToOne(self, a, b, c): self.d.append("C " + " ".join(self._p(q) for q in (a, b, c)))
    def _closePath(self): self.d.append("Z")

font = TTFont(os.environ.get("LIQUID_FONT", os.path.join(HERE, "..", "assets", "fonts", "unbounded-900.woff2")))
gs, cmap = font.getGlyphSet(), font.getBestCmap()
CAP = font["OS/2"].sCapHeight

def glyph(ch):
    for c in (ord(ch.upper()), ord(ch), ord("?")):
        if c in cmap:
            return gs[cmap[c]]
    return gs[".notdef"]

def top_of(word):
    """height the word is scaled to: cap height, or taller if a letter carries an accent (Á, Ñ) so it stays in frame"""
    tops = [CAP]
    for ch in word:
        bp = BoundsPen(gs); glyph(ch).draw(bp)
        if bp.bounds: tops.append(bp.bounds[3])
    return max(tops)

def ink(ch):
    """(xMin, ink width) of a glyph, so letters are spaced by what is drawn, not by the font's advance"""
    bp = BoundsPen(gs); glyph(ch).draw(bp)
    if not bp.bounds:
        return 0, (glyph(ch).width or 1)
    return bp.bounds[0], max(1, bp.bounds[2] - bp.bounds[0])

def draw(ch, f):
    pen = WarpPen(gs, f); glyph(ch).draw(pen); return " ".join(pen.d)

def smooth(v, k=25):
    return np.convolve(np.pad(v, k // 2, mode="edge"), np.ones(k) / k, mode="valid")

def matte_at(mask, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", mask, "-frames:v", "1",
                          "-vf", f"scale={W}:{H},format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    if len(raw) != W * H:
        return np.zeros((H, W), bool)
    return np.frombuffer(raw, np.uint8).reshape(H, W) > 128

def grad(gid, col, x1, y1, x2, y2):
    return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}">'
            f'<stop offset="0" stop-color="{col[0]}" stop-opacity=".75"/><stop offset=".35" stop-color="{col[1]}" stop-opacity=".55"/>'
            f'<stop offset=".7" stop-color="{col[2]}" stop-opacity=".32"/><stop offset="1" stop-color="{col[3]}" stop-opacity=".2"/></linearGradient>')

def horizontal(word, x0, x1, depth_at):
    inks = [ink(c) for c in word]; adv = [a for _, a in inks]; tot = x1 - x0 - GAP * (len(word) - 1); CAP = top_of(word)
    ds, x = [], x0
    for ch, (m, a) in zip(word, inks):
        w = tot * a / sum(adv)
        ds.append(draw(ch, lambda fx, fy, x=x, w=w, a=a, m=m: (x + (fx - m) / a * w, TOP + (1 - fy / CAP) * depth_at(x + (fx - m) / a * w))))
        x += w + GAP
    return "|".join(ds)

def vertical(word, side, y0, y1, width_at):
    """left: reads bottom->top, tops on the left edge. right: reads top->bottom, tops on the right edge."""
    inks = [ink(c) for c in word]; adv = [a for _, a in inks]; tot = y1 - y0 - GAP * (len(word) - 1); CAP = top_of(word)
    ds = []
    if side == "left":
        y = y1
        for ch, (m, a) in zip(word, inks):
            L = tot * a / sum(adv)
            ds.append(draw(ch, lambda fx, fy, y=y, L=L, a=a, m=m: (EDGE + (1 - fy / CAP) * width_at(y - (fx - m) / a * L), y - (fx - m) / a * L)))
            y -= L + GAP
    else:
        y = y0
        for ch, (m, a) in zip(word, inks):
            L = tot * a / sum(adv)
            ds.append(draw(ch, lambda fx, fy, y=y, L=L, a=a, m=m: (W - EDGE - (1 - fy / CAP) * width_at(y + (fx - m) / a * L), y + (fx - m) / a * L)))
            y += L + GAP
    return "|".join(ds)

def layout(words, B, force_band=False, first_color=RED):
    head_top = smooth(np.array([np.argmax(B[:, x]) if B[:, x].any() else H for x in range(W)], float))
    left_edge = smooth(np.array([np.nonzero(r)[0].min() if r.any() else W for r in B], float))
    right_edge = smooth(np.array([np.nonzero(r)[0].max() if r.any() else 0 for r in B], float))
    # a column is never wider than 330 px: rows with no matte (above the head) would otherwise span the frame
    lw = lambda y: float(np.clip(left_edge[int(np.clip(y, 0, H - 1))] - EDGE + TUCK, 0, 330))
    rw = lambda y: float(np.clip(W - EDGE - right_edge[int(np.clip(y, 0, H - 1))] + TUCK, 0, 330))
    def col_span(widthf, y_from):
        ys = [y for y in range(int(y_from), H - 40, 10) if widthf(y) >= 140]   # thinner columns squash letters past reading
        if not ys: return None
        run, best, prev = [ys[0]], [ys[0]], ys[0]
        for y in ys[1:]:
            run = run + [y] if y - prev <= 10 else [y]; prev = y
            if len(run) > len(best): best = run
        return (best[0], best[-1]) if best[-1] - best[0] >= 280 else None
    other = CREAM if first_color is RED else RED
    colors = [first_color, other, first_color]
    out = []
    band_ok = head_top.min() - TOP >= 120
    if len(words) == 1:
        lcol, rcol = col_span(lw, TOP), col_span(rw, TOP)
        area_band = (W - 2 * EDGE) * max(0, np.median(head_top) - TOP) if band_ok else 0
        area_l = (lcol[1] - lcol[0]) * np.median([lw(y) for y in range(*lcol, 20)]) if lcol else 0
        area_r = (rcol[1] - rcol[0]) * np.median([rw(y) for y in range(*rcol, 20)]) if rcol else 0
        best = max(("band", area_band), ("left", area_l), ("right", area_r), key=lambda t: t[1])[0]
        if band_ok:
            best = "band"   # the band is the liquid look (feet pour down around the head); side columns read as flat poles (C1086)
        if force_band and band_ok:
            best = "band"
        wd = words[0]
        if best == "band":
            # a letter may be at most ~3.2x as tall as it is wide, or long words turn into skinny stretched poles
            lwid = (W - 2 * EDGE) / len(wd)
            dmax = min(1240, max(560, 3.2 * lwid) if len(wd) > 3 else 1240)   # >= ENSEÑA depth so long words still pour (C1086)
            # feet follow the head contour (+ the tuck): no depth floor, a floor pushed the middle letters behind the head
            dep = lambda x: min(dmax, max(160, head_top[int(np.clip(x, 0, W - 1))] - TOP + TUCK))
            out.append(dict(i=0, w=wd, d=horizontal(wd, EDGE, W - EDGE, dep), g=("v", TOP, TOP + dmax), c=first_color))
        else:
            span, wf = (lcol, lw) if best == "left" else (rcol, rw)
            out.append(dict(i=0, w=wd, d=vertical(wd, best, span[0], span[1], wf), g=(best, None, None), c=first_color))
        return out
    # 2-3 words: the column (largest open side) takes the longest word; the rest share the top band
    band_h = 470
    lcol, rcol = col_span(lw, TOP + band_h + WGAP), col_span(rw, TOP + band_h + WGAP)
    al = (lcol[1] - lcol[0]) * np.median([lw(y) for y in range(*lcol, 20)]) if lcol else 0
    ar = (rcol[1] - rcol[0]) * np.median([rw(y) for y in range(*rcol, 20)]) if rcol else 0
    side = "left" if al >= ar else "right"
    span, wf = (lcol, lw) if side == "left" else (rcol, rw)
    long_i = max(range(len(words)), key=lambda i: len(words[i]))
    rest = [i for i in range(len(words)) if i != long_i]
    if span:
        out.append(dict(i=long_i, w=words[long_i], d=vertical(words[long_i], side, span[0], span[1], wf), g=(side, None, None)))
    else:
        rest = list(range(len(words)))
    tot = sum(len(words[i]) for i in rest)
    x = EDGE
    for i in rest:
        w = (W - 2 * EDGE - WGAP * (len(rest) - 1)) * len(words[i]) / tot
        dep = lambda xx: min(band_h, max(160, head_top[int(np.clip(xx, 0, W - 1))] - TOP + TUCK))
        out.append(dict(i=i, w=words[i], d=horizontal(words[i], x, x + w, dep), g=("v", TOP, TOP + band_h)))
        x += w + WGAP
    out.sort(key=lambda o: o["i"])
    for n, o in enumerate(out):
        o["c"] = colors[n % 3]
    return out

def bbox(d):
    nums = list(map(float, re.findall(r"-?\d+\.?\d*", d)))
    xs, ys = nums[0::2], nums[1::2]
    return [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]

if __name__ == "__main__":
    proj = sys.argv[1]
    P = json.load(open(os.path.join(proj, "plan.json")))
    mask = os.path.join(proj, "assets", "mask.mp4")
    res = {}
    for k, m in enumerate(P["moments"]):
        words = m["text"].split()[:3]
        if len(m["text"].split()) > 3:
            print(f"moment {k}: more than 3 words, keeping {words}")
        B = matte_at(mask, m["t"] + 0.3)
        items = layout(words, B, force_band=m.get("band", False), first_color=CREAM if k % 2 else RED)
        for n, it in enumerate(items):
            kind, gid = it["g"][0], f"lq{k}_{n}"
            if kind == "v":
                it["grad"] = grad(gid, it["c"], 0, it["g"][1], 0, it["g"][2])
            elif kind == "left":
                it["grad"] = grad(gid, it["c"], EDGE, 0, EDGE + 380, 0)
            else:
                it["grad"] = grad(gid, it["c"], W - EDGE, 0, W - EDGE - 380, 0)
            it["gid"], it["box"] = gid, bbox(it["d"])
            it.pop("c"); it.pop("g")
        res[str(k)] = items
        print(k, m["text"], [(it["w"], it["box"]) for it in items])
    json.dump(res, open(os.path.join(proj, "liquid.json"), "w"))
