#!/usr/bin/env python3
"""plan.py <project_dir> [--every 1.6]  -> <project>/plan.json (a SKELETON for you to edit)
Proposes a keyword moment every ~1.6 s: the 1-2 strongest words said in that window (long, not filler).
It cannot judge meaning: rewrite each moment's text with the words that carry the line (numbers, names, the
punchline), add icons and beats, and delete moments that say nothing. Keep something new on screen every <= 1.5 s
(a word group, an icon entrance or a beat)."""
import json, os, re, sys, unicodedata

proj = sys.argv[1]
every = float(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 1.6
W = json.load(open(os.path.join(proj, "words.json")))
STOP = set("""que con los las del por para una uno unos unas como pero porque cuando donde este esta esto estos estas
ese esa eso esos esas aqui ahi ahora muy mas todo toda todos todas tiene tienen hacer puede puedes vas voy van
estas estan estamos solo nada algo bien entonces tambien sobre entre desde hasta cada aunque mismo misma literal
that this with from have your just what when they them then there their about would could should really going
because which while into very more some like""".split())

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalnum())

def clean(w):
    return re.sub(r"[^\wÁÉÍÓÚÜÑáéíóúüñ]", "", w).upper()

dur = W[-1][1] if W else 0
moments, t = [], (W[0][0] if W else 0)
while t < dur - 0.4:
    win = [w for w in W if t <= w[0] < t + every]
    cands = [clean(w[2]) for w in win if len(norm(w[2])) >= 4 and norm(w[2]) not in STOP] or \
            [clean(w[2]) for w in win if len(norm(w[2])) >= 3]
    seen, pick = set(), []
    for c in sorted(cands, key=len, reverse=True):
        if c and c not in seen and sum(len(p) for p in pick) + len(c) <= 18:
            pick.append(c); seen.add(c)
        if len(pick) == 2:
            break
    if pick:
        order = [c for c in (clean(w[2]) for w in win) if c in pick]
        start = next(w[0] for w in win if clean(w[2]) == order[0])
        moments.append(dict(t=round(start, 3), text=" ".join(dict.fromkeys(order))))
    t += every
for a, b in zip(moments, moments[1:]):
    a["end"] = round(min(b["t"], a["t"] + 2.4), 3)
if moments:
    moments[-1]["end"] = round(min(dur, moments[-1]["t"] + 2.4), 3)
for m in moments:
    m["icon"] = None
plan = dict(dur=round(dur + 0.3, 3), moments=moments, beats=[], cuts=[], music=None, grade=True)
json.dump(plan, open(os.path.join(proj, "plan.json"), "w"), ensure_ascii=False, indent=1)
print(len(moments), "moments ->", os.path.join(proj, "plan.json"))
