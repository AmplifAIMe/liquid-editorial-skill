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
    for sz in ((380, 330, 290, 250, 210) if small else (640, 580, 520, 460, 400, 340, 290, 250)):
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
# transition sounds sit far under the music (C1086: "incredibly annoying… you can't even hear the music"): -14 dB whooshes/swipes
TRANSITION_GAIN = {"whoosh": 0.2, "swipe": 0.2, "boom": 0.3}
def audio(src, t, d, vol, tr=None):
    vol = round(vol * TRANSITION_GAIN.get(src, 1.0), 4)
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
    # every other letter a shade lighter, so glued letters (no gaps) still read one by one
    ALT = ' opacity=".72"'
    paths = "".join(f'<g class="lw" id="w{k}_{n}">' + "".join(f'<path d="{ld}" fill="url(#{it["gid"]})"{ALT if li % 2 else ""}/>'
                                                       for li, ld in enumerate(it["d"].split("|"))) + '</g>' for n, it in enumerate(items))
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

SL = []
for b in P.get("beats", []):   # full-screen beats: they cover the speaker, the voice keeps going
    kind, t0, d = b["beat"], round(b["t"], 3), round(b["d"], 3); bid = f"beat{len(beats)}"
    report["hits"].append(t0)
    if kind == "card":   # a word card: big stacked lines + a sticker
        lines = "".join(f"<span>{H_.escape(s)}</span>" for s in b.get("lines", ["¡ÓRALE!"]))
        img = f'<img class="cicon" src="assets/icons/{icon_file(b["icon"])}">' if b.get("icon") else ""
        beats.append(f'<div id="{bid}" class="clip full card" data-start="{t0}" data-duration="{d}"><div class="cbg"></div><div class="ctext">{lines}</div>{img}</div>')
        SL.append((f"#{bid}", t0, round(t0 + d, 3)))
        js.append(f'tl.fromTo("#{bid} .cbg", {{scale: 1.25}}, {{scale: 1, duration: 0.35, ease: "expo.out"}}, {t0});')
        js.append(f'tl.fromTo("#{bid} .ctext span", {{yPercent: 120, rotationX: 70, transformPerspective: 900}}, {{yPercent: 0, rotationX: 0, transformPerspective: 900, duration: 0.4, stagger: 0.12, ease: "expo.out"}}, {t0});')
        if img:
            js.append(f'tl.fromTo("#{bid} .cicon", {{scale: 0, rotation: -25}}, {{scale: 1, rotation: 0, duration: 0.55, ease: "elastic.out(1, 0.45)"}}, {round(t0 + 0.25, 3)});')
        js.append(f'tl.to("#{bid} > *", {{opacity: 0, duration: 0.12}}, {round(t0 + d - 0.12, 3)});')
        audio("boom", t0, 1.0, 0.2, 13)
    elif kind == "site":   # a real page capture (tall PNG, 1080 wide) slides up, scrolls, whips out
        beats.append(f'<div id="{bid}" class="clip full site" data-start="{t0}" data-duration="{d}"><div class="scroll"><img src="{b["img"]}"></div></div>')
        SL.append((f"#{bid}", t0, round(t0 + d, 3)))
        js.append(f'tl.fromTo("#{bid} img", {{y: 0}}, {{y: -{b.get("scroll", 1500)}, duration: {round(max(0.3, d - 0.6), 3)}, ease: "power1.inOut"}}, {round(t0 + 0.3, 3)});')
        audio("swipe", t0, 0.8, 0.3, 11); audio("whoosh", t0 + d - 0.3, 0.8, 0.26, 11)
    elif kind == "grid":   # 9 images fill the screen 3x3: centre first, then corners, then edges
        imgs = b["imgs"][:9]
        tiles = "".join(f'<div class="gt" style="left:{(i % 3) * 360}px;top:{(i // 3) * 640}px"><img src="{src}"></div>' for i, src in enumerate(imgs))
        beats.append(f'<div id="{bid}" class="clip full grid" data-start="{t0}" data-duration="{d}">{tiles}</div>')
        SL.append((f"#{bid}", t0, round(t0 + d, 3)))
        for j, i in enumerate(i for i in [4, 0, 2, 6, 8, 1, 3, 5, 7] if i < len(imgs)):
            js.append(f'tl.fromTo("#{bid} .gt:nth-child({i + 1})", {{scale: 0, rotation: {(-1) ** i * 8}}}, {{scale: 1, rotation: 0, duration: 0.38, ease: "back.out(1.6)"}}, {round(t0 + j * 0.09, 3)});')
            audio("pop", t0 + j * 0.09, 0.35, 0.14, 14 + j % 2)
        js.append(f'tl.fromTo("#{bid} .gt img", {{scale: 1.15}}, {{scale: 1, duration: {d}, ease: "none"}}, {t0});')
        js.append(f'tl.to("#{bid} .gt", {{scale: 0, duration: 0.16, stagger: 0.015, ease: "back.in(2)"}}, {round(t0 + d - 0.3, 3)});')
    elif kind == "broll":   # full-screen photo or clip over the speaker: circle reveal, slow push-in, optional word + sticker
        src = b["src"]; vid = src.lower().endswith((".mp4", ".mov", ".webm"))
        # a video must be its own timed element (never nested in a timed div), with an id, or the renderer freezes it
        f169 = b.get("frame169")   # a 16:9 clip shown whole (never cropped to a hand): centred, MG above and below
        vstyle = "position:absolute;left:0;top:656px;width:1080px;height:608px;object-fit:cover;border-radius:28px" if f169 else "object-fit:cover"
        vel = (f'<video id="{bid}v" class="clip {"" if f169 else "full "}bmv" src="{src}" data-start="{t0}" data-duration="{d}" data-track-index="{40 + len(beats)}" '
               f'muted playsinline style="{vstyle}"></video>') if vid else ""
        med = "" if vid else f'<img class="bm" src="{src}">'
        pos = b.get("pos", "50% 50%")
        fs = min(120, int(1000 / (0.9 * max(len(w) for w in b["label"].split())))) if b.get("label") else 120   # longest word fits the width
        label = (f'<div class="blabel" style="font-size:{fs}px">{"".join(f"<span>{H_.escape(w)}</span>" for w in b["label"].split())}</div>') if b.get("label") else ""
        img = f'<img class="bicon" src="assets/icons/{icon_file(b["icon"])}">' if b.get("icon") else ""
        # options: fit cover|contain, z0/z1 = start/end zoom, origin = zoom centre (a screenshot "camera move"),
        # ease (default none), reveal false = continue the previous beat's picture without a new circle reveal
        fit, z0, z1 = b.get("fit", "cover"), b.get("z0", 1.18), b.get("z1", 1.0)
        org, ease = b.get("origin", "50% 45%"), b.get("ease", "none")
        rays = '<div class="rays"></div>' if b.get("logo") else ""
        line = ""   # the accent line lives inside the label, above the words, so it never strikes a second line
        cap = (f'<div class="bcap"><img src="{b["capicon"]}">{H_.escape(b["caption"])}</div>' if b.get("caption") else "")
        cls = f'clip full broll{" b169" if f169 else (" bv" if vid else "")}{" blogo" if rays else ""}'
        div = f'<div id="{bid}" class="{cls}" data-start="{t0}" data-duration="{d}" style="--pos:{pos};--fit:{fit};--org:{org}">{rays}{med}<div class="bshade"></div>{label}{line}{cap}{img}</div>'
        beats.append(div + vel if f169 else vel + div)   # 16:9: the clip sits on top of its dark stage
        sel = f"#{bid}v, #{bid}" if vid else f"#{bid}"
        if b.get("reveal", True):
            SL.append((sel, t0, round(t0 + d, 3)))   # slide in from the right / out to the left (C1086: "just a slide-in")
        if rays:
            js.append(f'tl.fromTo("#{bid} .rays", {{rotation: 0, scale: 0.3, opacity: 0}}, {{rotation: 40, scale: 1, opacity: 1, duration: {d}, ease: "power1.out"}}, {t0});')
        js.append(f'tl.fromTo("{f"#{bid}v" if vid else f"#{bid} .bm"}", {{scale: {z0}}}, {{scale: {z1}, duration: {d}, ease: "{ease}"}}, {t0});')
        if label:
            js.append(f'tl.fromTo("#{bid} .blabel span", {{yPercent: 60, opacity: 0}}, {{yPercent: 0, opacity: 1, duration: 0.4, stagger: 0.07, ease: "power3.out"}}, {round(t0 + 0.18, 3)});')
            report["hits"].append(round(t0 + 0.12 + d / 2, 3) if d > 2.4 else t0)
        if cap:
            js.append(f'tl.fromTo("#{bid} .bcap", {{y: 120, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.45, ease: "back.out(1.8)"}}, {round(t0 + 0.3, 3)});')
        if img:
            ti = round(t0 + min(0.9, d * 0.4), 3); report["hits"].append(ti)
            js.append(f'tl.fromTo("#{bid} .bicon", {{scale: 0, rotation: -20, x: 300}}, {{scale: 1, rotation: 0, x: 0, duration: 0.55, ease: "elastic.out(1, 0.5)"}}, {ti});')
            js.append(f'tl.to("#{bid} .bicon", {{rotation: 6, y: -18, duration: 0.5, yoyo: true, repeat: {max(1, int(d * 2))}, ease: "sine.inOut"}}, {round(ti + 0.5, 3)});')
            audio("pop", ti, 0.35, 0.16, 15)
        audio("whoosh", t0, 0.8, 0.24, 10)
    elif kind == "bigicon":   # one sticker owns the screen (a logo reveal, a number): dark stage, sticker huge, optional lines
        src = icon_file(b["icon"]); base = os.path.splitext(src)[0]; anim = os.path.join(A, "anim", base + ".webm")
        isv = os.path.exists(anim)
        vel = (f'<video id="{bid}v" class="clip giv" src="assets/anim/{base}.webm" data-start="{t0}" data-duration="{d}" data-track-index="{40 + len(beats)}" '
               f'muted playsinline style="position:absolute;left:40px;top:460px;width:1000px;height:1000px;object-fit:contain"></video>') if isv else ""
        el = "" if isv else f'<img class="gi" src="assets/icons/{src}">'
        lines = "".join(f"<span>{H_.escape(x)}</span>" for x in b.get("lines", []))
        acc = b.get("accent", "#ffd23f")   # rings + sparkles take the logo's own colour (C1086: orange for the orange platform); no rays
        sparks = "".join(f'<svg class="gsp" style="left:{x}px;top:{y}px" viewBox="-1 -1 2 2"><path d="{STAR}" fill="{c}"/></svg>'
                         for x, y, c in ((150, 520, acc), (880, 470, "#ffffff"), (110, 1300, "#ffffff"), (900, 1380, acc), (520, 380, acc), (540, 1500, "#ffffff")))
        beats.append(f'<div id="{bid}" class="clip full bigicon" data-start="{t0}" data-duration="{d}" style="--acc:{acc}"><div class="gbg"></div>'
                     f'<div class="gring"></div><div class="gring g2"></div>{sparks}{el}<div class="gtext">{lines}</div></div>' + vel)
        gsel = f"#{bid}v" if isv else f"#{bid} .gi"
        SL.append((f"#{bid}, #{bid}v" if isv else f"#{bid}", t0, round(t0 + d, 3)))
        js.append(f'tl.fromTo("{gsel}", {{scale: 2.4, rotation: -18, filter: "blur(18px)"}}, {{scale: 1, rotation: 0, filter: "blur(0px)", duration: 0.32, ease: "power4.in"}}, {t0});')
        js.append(f'tl.fromTo("{gsel}", {{scaleX: 1.22, scaleY: 0.8}}, {{scaleX: 1, scaleY: 1, duration: 0.5, ease: "elastic.out(1.2, 0.35)", immediateRender: false}}, {round(t0 + 0.32, 3)});')
        js.append(f'tl.fromTo("#{bid} .gring", {{scale: 0.1, opacity: 1}}, {{scale: 2.6, opacity: 0, duration: 0.7, stagger: 0.15, ease: "expo.out"}}, {round(t0 + 0.3, 3)});')
        js.append(f'tl.fromTo("#{bid} .gsp", {{scale: 0, rotation: -90}}, {{scale: 1, rotation: 0, duration: 0.45, stagger: 0.05, ease: "back.out(3)"}}, {round(t0 + 0.34, 3)});')
        js.append(f'tl.to("#{bid} .gsp", {{scale: 0.6, rotation: 45, duration: 0.6, yoyo: true, repeat: {max(1, int(d * 1.6))}, stagger: 0.1, ease: "sine.inOut"}}, {round(t0 + 0.8, 3)});')
        report["hits"].append(round(t0 + 0.34, 3))
        if lines:
            js.append(f'tl.fromTo("#{bid} .gtext span", {{yPercent: 120, opacity: 0}}, {{yPercent: 0, opacity: 1, duration: 0.35, stagger: 0.1, ease: "expo.out"}}, {round(t0 + 0.3, 3)});')
            report["hits"].append(round(t0 + 0.3, 3))
        audio("boom", t0, 1.0, 0.2, 13)
    elif kind == "compare":   # two platforms stacked: logo + thumbnail slide in, then views pop (views_at), then money lands (money_at)
        rows = ""
        for r_i, r in enumerate(b["rows"][:2]):
            win = " win" if r.get("win") else ""
            rows += (f'<div class="crow r{r_i}{win}"><div class="chead"><img class="clogo" src="{r["logo"]}"><div class="cmoney">{H_.escape(r["money"])}</div></div>'
                     f'<div class="cthumb"><img src="{r["thumb"]}"><div class="cviews">{H_.escape(r["views"])}</div></div></div>')
        beats.append(f'<div id="{bid}" class="clip full compare" data-start="{t0}" data-duration="{d}"><div class="cmpbg"></div>{rows}</div>')
        SL.append((f"#{bid}", t0, round(t0 + d, 3)))
        js.append(f'tl.fromTo("#{bid} .r0", {{xPercent: -110}}, {{xPercent: 0, duration: 0.5, ease: "expo.out"}}, {round(t0 + 0.1, 3)});')
        r1 = round(b.get("r1_at", t0 + 0.35), 3)   # the second platform lands when its name is said
        js.append(f'tl.fromTo("#{bid} .r1", {{xPercent: 110}}, {{xPercent: 0, duration: 0.5, ease: "expo.out"}}, {r1});')
        report["hits"].append(r1)
        js.append(f'tl.fromTo("#{bid} .cthumb img", {{scale: 1.12}}, {{scale: 1, duration: {d}, ease: "none"}}, {t0});')
        va, ma = round(b.get("views_at", t0 + d * 0.35), 3), round(b.get("money_at", t0 + d * 0.7), 3)
        js.append(f'tl.fromTo("#{bid} .cviews", {{scale: 0, rotation: -8}}, {{scale: 1, rotation: 0, duration: 0.45, stagger: 0.25, ease: "back.out(2.2)"}}, {va});')
        js.append(f'tl.fromTo("#{bid} .r0 .clogo", {{scale: 0, rotation: -20}}, {{scale: 1, rotation: 0, duration: 0.6, ease: "elastic.out(1, 0.45)"}}, {round(t0 + 0.15, 3)});')
        js.append(f'tl.fromTo("#{bid} .r1 .clogo", {{scale: 0, rotation: -20}}, {{scale: 1, rotation: 0, duration: 0.6, ease: "elastic.out(1, 0.45)"}}, {round(r1 + 0.15, 3)});')
        js.append(f'tl.fromTo("#{bid} .cmoney", {{scale: 0, opacity: 0}}, {{scale: 1, opacity: 1, duration: 0.45, stagger: 0.3, ease: "back.out(2)"}}, {ma});')
        for r_i, r in enumerate(b["rows"][:2]):   # the money counts up from $0 while it lands
            n = int(re.sub(r"[^0-9]", "", r["money"]) or 0)
            js.append(f'(function(){{ const el = document.querySelector("#{bid} .r{r_i} .cmoney"); const o = {{v: 0}}; '
                      f'tl.fromTo(o, {{v: 0}}, {{v: {n}, duration: 0.7, ease: "power2.out", onUpdate: () => {{ el.textContent = "$" + Math.round(o.v).toLocaleString("en-US"); }}}}, {round(ma + r_i * 0.3, 3)}); }})();')
        js.append(f'tl.to("#{bid} .win .cmoney", {{scale: 1.08, color: "#ffd23f", duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out"}}, {round(ma + 0.75, 3)});')
        js.append(f'tl.to("#{bid} .crow:not(.win)", {{opacity: 0.45, duration: 0.3}}, {round(ma + 0.75, 3)});')
        for h in (t0, va, ma, round(ma + 0.75, 3)):
            report["hits"].append(h)
        audio("whoosh", t0, 0.8, 0.24, 10); audio("pop", va, 0.35, 0.18, 14); audio("pop", va + 0.25, 0.35, 0.18, 15)
        audio("boom", ma + 0.75, 1.0, 0.22, 13)
    else:
        sys.exit(f"unknown beat kind: {kind} (card, site, grid, broll, bigicon, compare; write custom beats into build.py by hand)")

for sel, a, z in SL:   # every full-screen beat slides in from the right; it slides out to the left when the face returns
    js.append(f'tl.fromTo("{sel}", {{xPercent: 100}}, {{xPercent: 0, duration: 0.38, ease: "power3.out"}}, {a});')
    if not any(abs(a2 - z) < 0.08 for _, a2, _ in SL):
        js.append(f'tl.to("{sel}", {{xPercent: -100, duration: 0.3, ease: "power3.in"}}, {round(z - 0.3, 3)});')
    audio("swipe", a, 0.6, 0.22, 11)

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
  .broll {{ overflow: hidden; background: #000; }}
  .slab {{ position: absolute; left: 0; top: -100px; width: 220px; height: 2120px; background: linear-gradient(90deg, #ff3b3b, #ffd23f); box-shadow: 0 0 60px rgba(255,59,59,.8); }}
  .sline {{ position: absolute; left: 0; top: 955px; width: 1080px; height: 10px; background: #fff; box-shadow: 0 0 40px #fff; transform-origin: 50% 50%; }}
  .bring {{ position: absolute; left: 340px; top: 664px; width: 400px; height: 400px; border-radius: 50%; border: 18px solid #ffd23f; box-sizing: border-box; }}
  .rays {{ position: absolute; left: -540px; top: -60px; width: 2160px; height: 2160px; border-radius: 50%; background: repeating-conic-gradient(from 0deg, rgba(255,59,59,.28) 0deg 9deg, rgba(0,0,0,0) 9deg 22deg); -webkit-mask: radial-gradient(circle, #000 20%, transparent 62%); mask: radial-gradient(circle, #000 20%, transparent 62%); }}
  .blogo .bm {{ position: absolute; }}
  .b169 {{ background: radial-gradient(circle at 50% 50%, #26262b, #08080a 72%); }}
  .b169 .bshade {{ display: none; }}
  .b169 .blabel {{ top: 260px; }}
  .b169 .bicon {{ top: 1300px; right: 60px; width: 300px; height: 300px; }}
  .broll .bcap {{ position: absolute; left: 60px; top: 1310px; display: flex; align-items: center; gap: 22px; padding: 18px 34px; border-radius: 999px; background: #F4F1EC; color: #0b0b0c; font-family: "Unbounded"; font-weight: 900; font-size: 44px; letter-spacing: -0.05em; }}
  .broll .bcap img {{ height: 56px; }}
  .bigicon .gring {{ position: absolute; left: 290px; top: 710px; width: 500px; height: 500px; border-radius: 50%; border: 22px solid var(--acc); box-sizing: border-box; }}
  .bigicon .gring.g2 {{ border-color: #ffffff; border-width: 10px; }}
  .bigicon .gsp {{ position: absolute; width: 90px; height: 90px; margin: -45px 0 0 -45px; overflow: visible; }}
  .broll.bv {{ background: transparent; }}
  .bmv {{ transform-origin: 50% 45%; }}
  .broll .bm {{ position: absolute; inset: 0; width: 1080px; height: 1920px; object-fit: var(--fit); object-position: var(--pos); transform-origin: var(--org); }}
  .broll .bshade {{ position: absolute; left: 0; right: 0; top: 0; height: 520px; background: linear-gradient(rgba(0,0,0,.45), rgba(0,0,0,0)); }}
  .broll .blabel {{ position: absolute; left: 40px; right: 40px; top: 70px; text-align: center; font-family: "Unbounded"; font-weight: 900; font-size: 120px; line-height: .92; letter-spacing: -0.06em; filter: drop-shadow(0 8px 24px rgba(0,0,0,.5)); }}
  /* no lines or bars on text, ever (creator 12/05): the words fade solid -> soft top to bottom, red / cream alternating */
  .broll .blabel span {{ display: inline-block; margin: 0 .12em; color: transparent; -webkit-background-clip: text; background-clip: text;
    background-image: linear-gradient(180deg, #ffffff 0%, #f1ece6 45%, rgba(185,178,170,.55) 100%); }}
  .broll .blabel span:nth-child(odd) {{ background-image: linear-gradient(180deg, #ff3b3b 0%, #e01622 45%, rgba(142,9,18,.55) 100%); }}
  .broll .bicon {{ position: absolute; right: 50px; top: 1080px; width: 400px; height: 400px; object-fit: contain; filter: drop-shadow(0 18px 30px rgba(0,0,0,.5)); }}
  .bigicon .gbg {{ position: absolute; inset: 0; background: radial-gradient(circle at 50% 45%, #2a2a2e, #0b0b0c 70%); }}
  .bigicon .gi {{ position: absolute; left: 40px; top: 460px; width: 1000px; height: 1000px; object-fit: contain; }}
  .bigicon .gtext {{ position: absolute; left: 0; right: 0; top: 230px; text-align: center; font-family: "Unbounded"; font-weight: 900; color: #F4F1EC; font-size: 120px; line-height: .95; letter-spacing: -0.06em; }}
  .bigicon .gtext span {{ display: block; }}
  .compare .cmpbg {{ position: absolute; inset: 0; background: radial-gradient(circle at 50% 40%, #1d1d21, #08080a 75%); }}
  .compare .crow {{ position: absolute; left: 70px; width: 940px; }}
  .compare .r0 {{ top: 90px; }} .compare .r1 {{ top: 820px; }}
  .compare .chead {{ display: flex; align-items: center; justify-content: space-between; height: 170px; }}
  .compare .clogo {{ height: 118px; max-width: 400px; object-fit: contain; object-position: left center; }}
  .compare .cmoney {{ font-family: "Unbounded"; font-weight: 900; font-size: 118px; letter-spacing: -0.07em; color: #F4F1EC; transform-origin: 100% 50%; white-space: nowrap; }}
  .compare .cthumb {{ position: relative; margin-top: 18px; width: 940px; height: 470px; border-radius: 34px; overflow: hidden; box-shadow: 0 24px 50px rgba(0,0,0,.6); }}
  .compare .cthumb img {{ width: 100%; height: 100%; object-fit: cover; }}
  .compare .cviews {{ position: absolute; left: 26px; bottom: 26px; padding: 14px 30px; border-radius: 999px; background: #F4F1EC; color: #0b0b0c; font-family: "Unbounded"; font-weight: 900; font-size: 54px; letter-spacing: -0.05em; }}
  .compare .r0 .cviews {{ background: #ff9900; }} .compare .r1 .cviews {{ background: #ff2a2a; color: #fff; }}
  .card .cbg {{ position: absolute; inset: 0; background: radial-gradient(circle at 50% 40%, #ff3b3b, #8e0912 75%); }}
  .card .ctext {{ position: absolute; left: 0; right: 0; top: 520px; text-align: center; font-family: "Unbounded"; font-weight: 900; color: #F4F1EC; font-size: 150px; line-height: .95; letter-spacing: -0.06em; }}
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
