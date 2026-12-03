#!/usr/bin/env python3
"""build.py <project_dir>  -> <project>/index.html (HyperFrames) + build_report.json (read by check.py)
Layers, back to front: graded plate, liquid words (liquid.json), speaker cut-out (assets/cutout.webm), icons + code FX,
full-screen beats, music + SFX. Each word appears when it is said (words.json) and the moment's group leaves together.
Icons: biggest size that fits off the face and off the words (the hoodie/chest is fine), entrance from the side,
wobble + squash the whole time, flies out at the end. A moment whose "icon" is a list is a burst (icons pile up)."""
import json, math, os, re, shutil, subprocess, sys, unicodedata, html as H_
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__)); SKILL = os.path.dirname(HERE)
proj = sys.argv[1]; A = os.path.join(proj, "assets")
P = json.load(open(os.path.join(proj, "plan.json")))
L = json.load(open(os.path.join(proj, "liquid.json")))
WORDS = json.load(open(os.path.join(proj, "words.json"))) if os.path.exists(os.path.join(proj, "words.json")) else []
M = P["moments"]; DUR = P["dur"]; CUTS = P.get("cuts", [])
MASK = os.path.join(A, "mask.mp4")

# assets the skill ships: font, synthesized SFX, stickers (never overwrite the user's own files)
for src, dst in ((os.path.join(SKILL, "assets", "fonts"), os.path.join(A, "fonts")),
                 (os.path.expanduser("~/.cache/liquid-editorial/sfx"), os.path.join(A, "sfx")),
                 (os.path.join(SKILL, "templates", "stickers"), os.path.join(A, "icons"))):
    os.makedirs(dst, exist_ok=True)
    if os.path.isdir(src):
        for f in os.listdir(src):
            if not os.path.exists(os.path.join(dst, f)):
                shutil.copy(os.path.join(src, f), dst)
if not os.path.exists(os.path.join(A, "sfx", "pop.wav")):
    subprocess.run(["zsh", os.path.join(HERE, "make_sfx.sh"), os.path.join(A, "sfx")], check=True, capture_output=True)
GRADE = ""
if P.get("grade", True):
    g = P["grade"] if isinstance(P.get("grade"), dict) else json.load(open(os.path.join(SKILL, "templates", "grade.json")))
    GRADE = f' data-color-grading="{H_.escape(json.dumps(g))}"'

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalnum())

def said_at(word, t0, t1, fallback):
    """first time the word is said inside the moment's window"""
    target = norm(word)
    for s, e, txt in WORDS:
        n = norm(txt)
        if t0 - 0.35 <= s <= t1 and target and n and (target in n or (n in target and len(n) > 1)):
            return round(max(s, t0), 3)
    return fallback

_mcache = {}
def matte(t):
    if t not in _mcache:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", MASK, "-frames:v", "1", "-vf",
                              "scale=1080:1920,format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
        _mcache[t] = np.frombuffer(raw, np.uint8).reshape(1920, 1080) > 128 if len(raw) == 1080 * 1920 else np.zeros((1920, 1080), bool)
    return _mcache[t]

def head_mask(t):
    """the head only (top of the matte to below the chin), grown 40 px: icons never cover the face"""
    B = matte(t)
    rows = np.nonzero(B[:, 270:810].any(1))[0]
    if not len(rows):
        return np.zeros_like(B)
    top = rows[0]
    widths = [np.ptp(np.nonzero(B[y])[0]) if B[y].any() else 0 for y in range(top, min(1919, top + 200))]
    head_w = float(np.median(widths[60:])) if len(widths) > 60 else 400
    chin = int(min(1919, top + 1.75 * head_w))
    Hm = B.copy(); Hm[chin:] = False
    return cv2.dilate(Hm.astype(np.uint8), np.ones((81, 81), np.uint8)) > 0

def icon_pos(t, items, extra=(), small=False):
    """biggest square that fits off the face and off the words, as high as it fits and near the centre;
    stays above y 1520 (TikTok caption zone)"""
    bx = [it["box"] for it in items] + list(extra); hm = head_mask(t)
    for sz in ((380, 330, 290, 250, 210) if small else (640, 580, 520, 460, 400, 340)):
        def ok(x, y):
            if hm[y:y + sz, x:x + sz].any():
                return False
            return not any(a - 20 < x + sz and x < c + 20 and b - 20 < y + sz and y < d + 20 for a, b, c, d in bx)
        good = [(x, y) for y in range(280, 1760 - sz + 1, 30) for x in range(20, 1060 - sz + 1, 30) if ok(x, y)]
        if good:
            x, y = min(good, key=lambda c: c[1] * 0.6 + 0.4 * abs(c[0] + sz / 2 - 540))
            return x, y, sz
    return None

layers, icons, beats, js, sfx = [], [], [], [], []
report = dict(dur=DUR, hits=[], icons=[], missing_icons=[], full=[])
STAR = "M0,-1 L.22,-.22 L1,0 L.22,.22 L0,1 L-.22,.22 L-1,0 L-.22,-.22Z"
FX_DEFAULT = {"bolt": "shake", "fire": "pulse", "rocket": "speed", "check": "confetti", "coin": "spin", "heart": "pulse",
              "question": "shake", "star": "sparkle", "skull": "frustrated"}
def audio(src, t, d, vol, tr=None):
    tr = 20 + len(sfx)   # one Studio lane per sound: overlapping hits on one lane trip the linter
    sfx.append(f'<audio id="sfx{len(sfx)}" class="clip" src="assets/sfx/{src}.wav" data-start="{round(t, 3)}" '
               f'data-duration="{round(min(d, DUR - t), 3)}" data-track-index="{tr}" data-volume="{vol}"></audio>')

def fx_layer(k, kind, ix, iy, isz, ti, dur):
    cx, cy, r = ix + isz / 2, iy + isz / 2, isz * 0.62
    els = []
    if kind in ("sparkle", "pulse", "spin"):
        for n in range(7):
            a = n / 7 * 2 * math.pi + 0.4
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
            col = "#FFD23F" if n % 2 else "#F4F1EC"
            els.append(f'<g transform="translate({x:.0f},{y:.0f})"><g class="fxp"><path d="{STAR}" transform="scale({22 + (n % 3) * 10})" fill="{col}" stroke="#111" stroke-width=".12"/></g></g>')
        js.append(f'tl.fromTo("#fx{k} .fxp", {{scale: 0, opacity: 0, transformOrigin: "50% 50%"}}, {{scale: 1, opacity: 1, duration: 0.3, stagger: 0.05, ease: "back.out(3)"}}, {round(ti + 0.45, 3)});')
        js.append(f'tl.to("#fx{k} .fxp", {{rotation: 90, scale: .6, duration: 0.5, stagger: {{each: 0.05, repeat: {max(1, int(dur / 0.5) - 1)}, yoyo: true}}, ease: "sine.inOut"}}, {round(ti + 0.8, 3)});')
    if kind == "speed":
        for n in range(5):
            els.append(f'<rect class="fxl" x="{ix - 40:.0f}" y="{iy + isz * (0.25 + n * 0.12):.0f}" width="{isz * 0.5:.0f}" height="10" rx="5" fill="#F4F1EC" stroke="#111" stroke-width="3"/>')
        js.append(f'tl.fromTo("#fx{k} .fxl", {{x: 120, scaleX: 0, opacity: 1, transformOrigin: "100% 50%"}}, {{x: -260, scaleX: 1, opacity: 0, duration: 0.45, stagger: {{each: 0.07, repeat: {max(1, int(dur / 0.45))}}}, ease: "power2.out"}}, {round(ti + 0.4, 3)});')
    if kind == "confetti":
        cols = ["#E8202A", "#FFD23F", "#F4F1EC", "#2BB3FF"]
        for n in range(16):
            a = n / 16 * 2 * math.pi
            els.append(f'<rect class="fxc" x="{cx - 18:.0f}" y="{cy - 10:.0f}" width="36" height="20" fill="{cols[n % 4]}" stroke="#111" stroke-width="2"/>')
            js.append(f'tl.fromTo("#fx{k} .fxc:nth-child({n + 1})", {{x: 0, y: 0, rotation: 0, opacity: 1}}, {{x: {math.cos(a) * isz * 0.9:.0f}, y: {math.sin(a) * isz * 0.9 + 160:.0f}, rotation: {360 + n * 40}, opacity: 0, duration: 1.4, ease: "power2.out"}}, {round(ti + 0.45 + (n % 4) * 0.03, 3)});')
    if kind == "frustrated":   # angry shake + sweat drops flying off
        js.append(f'tl.fromTo("#ic{k} .ia", {{x: -14, rotation: -3}}, {{x: 14, rotation: 3, duration: 0.05, repeat: {max(4, int(dur / 0.05) - 14)}, yoyo: true, ease: "none"}}, {round(ti + 0.6, 3)});')
        for n in range(6):
            a = math.pi * (0.15 + 0.7 * (n / 5)) + math.pi
            els.append(f'<g transform="translate({cx + math.cos(a) * isz * 0.25:.0f},{iy + isz * 0.3:.0f})"><path class="fxd" d="M0,-26 C14,-6 16,8 0,16 C-16,8 -14,-6 0,-26Z" fill="#9fd8ff" stroke="#111" stroke-width="4"/></g>')
        js.append(f'tl.fromTo("#fx{k} .fxd", {{x: 0, y: 0, opacity: 0, scale: .4}}, {{x: (i) => [-170, -110, -50, 50, 110, 170][i], y: (i) => [-60, -120, -150, -150, -120, -60][i], opacity: 1, scale: 1, duration: 0.45, stagger: {{each: 0.12, repeat: {max(1, int(dur / 0.9))}}}, ease: "power2.out"}}, {round(ti + 0.5, 3)});')
    if kind == "shake":
        js.append(f'tl.fromTo("#ic{k} .ia", {{x: -12}}, {{x: 12, duration: 0.06, repeat: {max(2, int(dur / 0.6) * 4)}, yoyo: true, ease: "none"}}, {round(ti + 0.6, 3)});')
    if kind == "spin":
        js.append(f'tl.fromTo("#ic{k} .ia", {{rotation: 0}}, {{rotation: 360, duration: {max(0.6, dur - 0.9):.2f}, ease: "power2.inOut"}}, {round(ti + 0.6, 3)});')
    if kind == "pulse":
        js.append(f'tl.fromTo("#ic{k} .ia", {{scale: 1}}, {{scale: 1.12, duration: 0.25, repeat: {max(2, int(dur / 0.25) - 2)}, yoyo: true, ease: "sine.inOut"}}, {round(ti + 0.6, 3)});')
    return (f'<div id="fx{k}" class="clip full fx" data-start="{ti}" data-duration="{dur}" data-layout-ignore>'
            f'<svg viewBox="0 0 1080 1920">{"".join(els)}</svg></div>')

def icon_file(name):
    if os.path.exists(os.path.join(A, "icons", name)):
        return name
    for ext in (".svg", ".png", ".webp"):
        if os.path.exists(os.path.join(A, "icons", name + ext)):
            return name + ext
    sys.exit(f"icon not found: assets/icons/{name}")

for k, m in enumerate(M):
    t0 = round(m["t"], 3); hold = round(m["end"] - m["t"], 3)
    for c in CUTS:   # never run a word group into a camera cut
        if t0 < c: hold = min(hold, round(c - t0 - 0.05, 3))
    last = k == len(M) - 1
    items = L[str(k)]
    defs = "".join(it["grad"] for it in items)
    paths = "".join(f'<g class="lw" id="w{k}_{n}"><path d="{it["d"]}" fill="url(#{it["gid"]})"/></g>' for n, it in enumerate(items))
    layers.append(f'<div id="m{k}" class="clip full" data-start="{t0}" data-duration="{hold}" data-layout-allow-occlusion '
                  f'data-layout-allow-overflow data-layout-ignore><svg viewBox="0 0 1080 1920"><defs>{defs}</defs>{paths}</svg></div>')
    for n, it in enumerate(items):
        t = said_at(it["w"], t0, t0 + hold - 0.4, round(t0 + n * 0.25, 3)) if n else t0
        js.append(f'tl.fromTo("#w{k}_{n}", {{opacity: 0, scale: 1.12, filter: "blur(14px)", transformOrigin: "50% 50%"}}, '
                  f'{{opacity: 1, scale: 1, filter: "blur(0px)", duration: 0.26, ease: "expo.out"}}, {t});')
        audio("thud", t, 0.7, 0.2); report["hits"].append(t)
    report["full"].append(round(min(t0 + hold - 0.1, t + 0.4), 3))   # when the whole group is on screen (for the board)
    ic = m.get("icon")
    if isinstance(ic, list):   # burst: icons piling up one after another
        placed = []
        for j, name in enumerate(ic):
            pos = icon_pos(t0 + 0.3, items, placed, small=True)
            if pos is None: break
            ix, iy, isz = pos; placed.append((ix, iy, ix + isz, iy + isz))
            ti = round(t0 + 0.1 + j * 0.16, 3)
            icons.append(f'<div id="ic{k}_{j}" class="clip icon" data-start="{ti}" data-duration="{round(t0 + hold - ti, 3)}" '
                         f'style="left:{ix}px;top:{iy}px;width:{isz}px;height:{isz}px"><img src="assets/icons/{icon_file(name)}"></div>')
            js.append(f'tl.fromTo("#ic{k}_{j} img", {{scale: 0, rotation: {(-1) ** j * 22}}}, {{scale: 1, rotation: {(-1) ** j * 6}, duration: 0.42, ease: "elastic.out(1, 0.5)"}}, {ti});')
            js.append(f'tl.fromTo("#ic{k}_{j} img", {{y: 0}}, {{y: -16, duration: 0.3, ease: "sine.inOut", repeat: {max(1, int((t0 + hold - ti - 0.6) / 0.3))}, yoyo: true}}, {round(ti + 0.42, 3)});')
            js.append(f'tl.to("#ic{k}_{j} img", {{scale: 0, duration: 0.14, ease: "back.in(2)"}}, {round(t0 + hold - 0.18, 3)});')
            audio("pop", ti, 0.4, 0.18); report["hits"].append(ti)
            report["icons"].append(dict(k=k, t=ti, box=[ix, iy, ix + isz, iy + isz]))
        if len(placed) < len(ic):
            report["missing_icons"].append(dict(k=k, placed=len(placed), wanted=len(ic)))
    elif ic:
        pos = icon_pos(t0 + 0.3, items)
        if pos is None:
            report["missing_icons"].append(dict(k=k, placed=0, wanted=1))
        else:
            ix, iy, isz = pos; ti = round(t0 + 0.18, 3); dur_i = round(hold - 0.18, 3)
            f = icon_file(ic); base = f.rsplit(".", 1)[0]
            anim = os.path.join(A, "anim", base + ".webm")
            if os.path.exists(anim):   # opt-in animated sticker (transparent webm)
                rate = round(min(2.5, max(1.0, 5.0 / max(0.5, dur_i - 0.3))), 3)
                icons.append(f'<div id="ic{k}" class="icon" style="left:{ix}px;top:{iy}px;width:{isz}px;height:{isz}px"><div class="ia">'
                             f'<video id="icv{k}" class="clip" src="assets/anim/{base}.webm" data-start="{ti}" data-duration="{dur_i}" '
                             f'data-playback-rate="{rate}" muted playsinline></video></div></div>')
            else:
                icons.append(f'<div id="ic{k}" class="clip icon" data-start="{ti}" data-duration="{dur_i}" '
                             f'style="left:{ix}px;top:{iy}px;width:{isz}px;height:{isz}px"><img class="ia" src="assets/icons/{f}"></div>')
                icons.append(fx_layer(k, m.get("fx") or FX_DEFAULT.get(base, "sparkle"), ix, iy, isz, ti, dur_i))
            side = -1 if ix + isz / 2 < 540 else 1
            js.append(f'tl.fromTo("#ic{k} .ia", {{x: {side * 900}, rotation: {side * 50}, scale: .5}}, {{x: 0, rotation: 0, scale: 1, duration: 0.6, ease: "back.out(1.5)"}}, {ti});')
            wob = max(1, int((hold - 0.9) / 0.42))
            js.append(f'tl.fromTo("#ic{k} .ia", {{rotation: -5, y: 0}}, {{rotation: 5, y: -24, duration: 0.42, ease: "sine.inOut", repeat: {wob}, yoyo: true}}, {round(ti + 0.6, 3)});')
            js.append(f'tl.fromTo("#ic{k} .ia", {{scaleX: 1, scaleY: 1}}, {{scaleX: 1.06, scaleY: .94, duration: 0.21, ease: "sine.inOut", repeat: {wob * 2}, yoyo: true}}, {round(ti + 0.6, 3)});')
            if not last:
                js.append(f'tl.to("#ic{k} .ia", {{y: -1400, rotation: {side * -30}, duration: 0.3, ease: "power3.in"}}, {round(t0 + hold - 0.3, 3)});')
            audio("pop", ti, 0.5, 0.22); report["hits"].append(ti)
            report["icons"].append(dict(k=k, t=ti, box=[ix, iy, ix + isz, iy + isz]))
    if not last:
        js.append(f'tl.to("#m{k} .lw", {{opacity: 0, filter: "blur(12px)", duration: 0.16, ease: "power3.in"}}, {round(t0 + hold - 0.18, 3)});')

for b in P.get("beats", []):   # full-screen beats: they cover the speaker, the voice keeps going
    kind, t0, d = b["beat"], round(b["t"], 3), round(b["d"], 3); bid = f"beat{len(beats)}"
    report["hits"].append(t0)
    if kind == "card":   # a word card: big stacked lines + a sticker
        lines = "".join(f"<span>{H_.escape(s)}</span>" for s in b.get("lines", ["¡ÓRALE!"]))
        img = f'<img class="cicon" src="assets/icons/{icon_file(b["icon"])}">' if b.get("icon") else ""
        beats.append(f'<div id="{bid}" class="clip full card" data-start="{t0}" data-duration="{d}"><div class="cbg"></div><div class="ctext">{lines}</div>{img}</div>')
        js.append(f'tl.fromTo("#{bid} .cbg", {{scale: 1.25}}, {{scale: 1, duration: 0.35, ease: "expo.out"}}, {t0});')
        js.append(f'tl.fromTo("#{bid} .ctext span", {{yPercent: 120, rotationX: 70, transformPerspective: 900}}, {{yPercent: 0, rotationX: 0, transformPerspective: 900, duration: 0.4, stagger: 0.12, ease: "expo.out"}}, {t0});')
        if img:
            js.append(f'tl.fromTo("#{bid} .cicon", {{scale: 0, rotation: -25}}, {{scale: 1, rotation: 0, duration: 0.55, ease: "elastic.out(1, 0.45)"}}, {round(t0 + 0.25, 3)});')
        js.append(f'tl.to("#{bid} > *", {{opacity: 0, duration: 0.12}}, {round(t0 + d - 0.12, 3)});')
        audio("boom", t0, 1.0, 0.2, 13)
    elif kind == "site":   # a real page capture (tall PNG, 1080 wide) slides up, scrolls, whips out
        beats.append(f'<div id="{bid}" class="clip full site" data-start="{t0}" data-duration="{d}"><div class="scroll"><img src="{b["img"]}"></div></div>')
        js.append(f'tl.fromTo("#{bid} .scroll", {{yPercent: 100, scale: .86, borderRadius: 60}}, {{yPercent: 0, scale: 1, borderRadius: 0, duration: 0.42, ease: "expo.out"}}, {t0});')
        js.append(f'tl.fromTo("#{bid} img", {{y: 0}}, {{y: -{b.get("scroll", 1500)}, duration: {round(max(0.3, d - 0.6), 3)}, ease: "power1.inOut"}}, {round(t0 + 0.3, 3)});')
        js.append(f'tl.to("#{bid} .scroll", {{xPercent: -110, filter: "blur(10px)", duration: 0.22, ease: "power3.in"}}, {round(t0 + d - 0.24, 3)});')
        audio("swipe", t0, 0.8, 0.3, 11); audio("whoosh", t0 + d - 0.3, 0.8, 0.26, 11)
    elif kind == "grid":   # 9 images fill the screen 3x3: centre first, then corners, then edges
        imgs = b["imgs"][:9]
        tiles = "".join(f'<div class="gt" style="left:{(i % 3) * 360}px;top:{(i // 3) * 640}px"><img src="{src}"></div>' for i, src in enumerate(imgs))
        beats.append(f'<div id="{bid}" class="clip full grid" data-start="{t0}" data-duration="{d}">{tiles}</div>')
        for j, i in enumerate(i for i in [4, 0, 2, 6, 8, 1, 3, 5, 7] if i < len(imgs)):
            js.append(f'tl.fromTo("#{bid} .gt:nth-child({i + 1})", {{scale: 0, rotation: {(-1) ** i * 8}}}, {{scale: 1, rotation: 0, duration: 0.38, ease: "back.out(1.6)"}}, {round(t0 + j * 0.09, 3)});')
            audio("pop", t0 + j * 0.09, 0.35, 0.14, 14 + j % 2)
        js.append(f'tl.fromTo("#{bid} .gt img", {{scale: 1.15}}, {{scale: 1, duration: {d}, ease: "none"}}, {t0});')
        js.append(f'tl.to("#{bid} .gt", {{scale: 0, duration: 0.16, stagger: 0.015, ease: "back.in(2)"}}, {round(t0 + d - 0.3, 3)});')
    else:
        sys.exit(f"unknown beat kind: {kind} (card, site, grid; write custom beats into build.py by hand)")

for t in CUTS:   # camera cuts get a punch-in whip on the real footage
    for vid in ("#plate", "#cut"):
        js.append(f'tl.fromTo("{vid}", {{scale: 1.3, transformOrigin: "50% 35%"}}, {{scale: 1, duration: 0.35, ease: "expo.out", immediateRender: false}}, {t});')
    audio("whoosh", t - 0.12, 0.8, 0.28, 9); report["hits"].append(t)

music = (f'<audio id="music" class="clip" src="{P["music"]}" data-start="0" data-duration="{DUR}" data-track-index="12" '
         f'data-volume="{P.get("music_volume", 0.065)}" data-fade-in="0.4" data-fade-out="1.2"></audio>') if P.get("music") else ""
nl = "\n    "
html = f"""<!doctype html>
<html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<style>
  @font-face {{ font-family: "Unbounded"; src: url("assets/fonts/unbounded-900.woff2") format("woff2"); font-weight: 900; }}
  html, body {{ margin: 0; background: #000; }}
  #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; background: #000; }}
  .full {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
  .full svg {{ position: absolute; inset: 0; width: 1080px; height: 1920px; overflow: visible; }}
  video.full {{ object-fit: cover; }}
  .icon {{ position: absolute; }}
  .icon .ia {{ width: 100%; height: 100%; transform-origin: 50% 70%; }}
  .icon img, .icon video {{ width: 100%; height: 100%; object-fit: contain; transform-origin: 50% 70%; filter: drop-shadow(0 14px 22px rgba(0,0,0,.45)); }}
  .site {{ overflow: hidden; }}
  .site .scroll {{ position: absolute; inset: 0; overflow: hidden; background: #111; }}
  .site img {{ display: block; width: 1080px; }}
  .grid {{ background: #0b0b0c; }}
  .grid .gt {{ position: absolute; width: 360px; height: 640px; overflow: hidden; border: 4px solid #0b0b0c; box-sizing: border-box; }}
  .grid .gt img {{ width: 100%; height: 100%; object-fit: cover; }}
  .card .cbg {{ position: absolute; inset: 0; background: radial-gradient(circle at 50% 40%, #ff3b3b, #8e0912 75%); }}
  .card .ctext {{ position: absolute; left: 0; right: 0; top: 520px; text-align: center; font-family: "Unbounded"; font-weight: 900; color: #F4F1EC; font-size: 150px; line-height: .95; letter-spacing: -0.03em; }}
  .card .ctext span {{ display: block; transform-origin: 50% 100%; }}
  .card .cicon {{ position: absolute; left: 370px; top: 900px; width: 340px; height: 340px; filter: drop-shadow(0 18px 30px rgba(0,0,0,.45)); }}
</style></head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{DUR}" data-width="1080" data-height="1920">
  <video{GRADE} id="plate" class="clip full" src="assets/plate.mp4" data-start="0" data-duration="{DUR}" data-track-index="0" playsinline data-has-audio="true" style="z-index:1"></video>
  <div id="words" class="full" style="z-index:3">
    {nl.join(layers)}
  </div>
  <video{GRADE} id="cut" class="clip full" src="assets/cutout.webm" data-start="0" data-duration="{DUR}" data-track-index="1" muted playsinline style="z-index:4"></video>
  <div id="icons" class="full" style="z-index:5">
    {nl.join(icons)}
  </div>
  <div id="beats" class="full" style="z-index:7">
    {nl.join(beats)}
  </div>
  {music}
  {nl.join(sfx)}
</div>
<script>
  const tl = gsap.timeline({{ paused: true }});
  {chr(10).join("  " + j for j in js)}
  window.__timelines = window.__timelines || {{}};
  window.__timelines["main"] = tl;
</script>
</body></html>
"""
open(os.path.join(proj, "index.html"), "w").write(html)
report["hits"] = sorted(set(round(h, 3) for h in report["hits"]))
json.dump(report, open(os.path.join(proj, "build_report.json"), "w"), indent=1)
print(f"built {proj}/index.html: {len(M)} moments, {len(report['icons'])} icons, {len(P.get('beats', []))} beats")
