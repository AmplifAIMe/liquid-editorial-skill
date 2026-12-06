---
name: liquid-editorial
description: 'Liquid Editorial, a short-form edit for talking-head videos (TikTok / Reels / Shorts, 9:16): giant keywords poured into the open space around the speaker, letters warped to their silhouette (Unbounded 900, red/cream, fading 75→20 % toward the body), the speaker cut out over the type, big cartoon stickers off the face that never stop moving, full-screen beats (word card, real site scroll, 3x3 grid), a cinematic grade, SFX and an optional music bed. Pipeline: plate + transcript → keyword plan → mattes → liquid layout → icons → build → check → snapshot board → render (HyperFrames). Use for "liquid editorial", "liquid type", "letras líquidas", "texto detrás de mí que siga mi silueta", "palabras gigantes alrededor de mí", "stickers que se mueven", "edit like the yachingamos video".'
---

# Liquid Editorial

A talking-head edit where each keyword is poured, once, into the empty space around the speaker. The letters are
real font outlines warped point by point, so their feet follow the head and shoulder contour; the speaker's cut-out
sits on top. Cartoon stickers enter from off-frame, wobble the whole time and leave. Every 1.5 s something new happens.

**Read `LOCAL.md` first if it exists** (gitignored, per-creator defaults: language, folders, music, grade). It overrides
the defaults here.

## Requirements

macOS for the built-in person matte (Apple Vision); elsewhere bring your own matte video. ffmpeg, Node 22+ (HyperFrames
runs with `npx hyperframes`), Python 3 with `numpy opencv-python fonttools brotli pillow`, optional `whisper-cli`.
Run once: `zsh ~/.claude/skills/liquid-editorial/tools/setup.sh`. Load the `hyperframes` skill if it is installed.

## Pipeline

`T=~/.claude/skills/liquid-editorial/tools`, `P=<project folder>` (new, empty, outside the skill).

1. **Plate.** The input is the finished cut (talking head, audio in). `zsh $T/matte.sh <plate.mp4> $P` writes
   `assets/plate.mp4` (scaled/cropped to 1080x1920 if needed), `assets/mask.mp4` (stabilized matte, used for layout)
   and `assets/cutout.webm` (speaker with alpha). The cut-out comes from the RAW soft matte, stabilized
   (`stabilize_mask.py` holds the edges still while the speaker is still), then eroded ~2 px. Do not swap in a
   binarized/"cleaned" matte: it drops blurred shoulders and hands, and the words then show over the speaker.
   No macOS: `MASK=<your matte.mp4> zsh $T/matte.sh ...` (white = person, same length as the plate).
2. **Transcript.** `python3 $T/words.py $P/assets/plate.mp4 $P <lang>` → `words.json` (`[[start, end, "word"], ...]`).
   Fix misheard names by hand.
3. **Plan.** `python3 $T/plan.py $P` writes a skeleton `plan.json` (a keyword moment every ~1.6 s). Then rewrite it
   yourself; the skeleton only guesses by word length. See "plan.json" below and the rules.
4. **Liquid layout.** `python3 $T/liquid.py $P` → `liquid.json` (SVG paths per word, gradients, bounding boxes).
5. **Icons.** Free default: the bundled stickers in `templates/stickers/` (star, bolt, fire, heart, check, coin,
   question, rocket, skull) plus code FX. Real logos and the creator's own PNG/SVG go in `$P/assets/icons/`.
   Optional paid stickers/animation: see "Optional: generated stickers" (ask first, every time).
6. **Build.** `python3 $T/build.py $P` → `index.html` (HyperFrames) + `build_report.json`.
7. **Check.** `python3 $T/check.py $P` must print `0 fail`. Fix the plan (shorter words, fewer words, `"band": true`,
   another icon, an extra moment) and repeat 4-7. Also run `npx hyperframes lint` in `$P` (warnings about repeated
   icon tweens are expected).
8. **Board.** `python3 $T/board.py $P` → `board.jpg`: one real frame per moment and beat. Look at every frame
   yourself (words readable, nothing on the face, icons big), then show it and **wait for a yes before rendering**.
9. **Render.** `cd $P && npx hyperframes render --quality delivery -o out.mp4` (use `draft` while iterating).
   Confirm the duration with `ffprobe` and look at a contact sheet of the render.

## plan.json

```json
{"dur": 31.2,
 "moments": [
  {"t": 0.05, "end": 1.35, "text": "WEY", "band": true, "icon": "question"},
  {"t": 1.41, "end": 2.7,  "text": "ATRÁS", "icon": "skull", "fx": "frustrated"},
  {"t": 3.9,  "end": 5.2,  "text": "UN CHINGO", "icon": ["star", "fire", "bolt", "heart"]},
  {"t": 6.0,  "end": 7.9,  "text": "TOMAR VENTAJA", "icon": "rocket"}
 ],
 "beats": [
  {"beat": "card", "t": 8.0, "d": 1.25, "lines": ["¿APENAS", "EMPIEZAS?"], "icon": "question"},
  {"beat": "site", "t": 12.4, "d": 1.6, "img": "assets/sites/mysite.png", "scroll": 1500},
  {"beat": "grid", "t": 15.0, "d": 2.4, "imgs": ["assets/grid/g0.jpg", "... 9 images"]}
 ],
 "cuts": [21.3],
 "music": "assets/music.mp3", "music_volume": 0.065,
 "grade": true}
```

- `t`/`end`: when the group appears and leaves (seconds in the plate). Each extra word pops when it is said.
- `text`: 1-3 words, UPPERCASE, the words that carry the line (a number, a name, the punchline). Never filler.
- `band: true`: a single word goes across the top band instead of a side column.
- `icon`: a sticker name or a file in `assets/icons/`; a list = a burst (icons pile up, for "un chingo de…").
  `fx`: sparkle, speed, confetti, shake, spin, pulse or frustrated (default picked per sticker).
- `beats`: full-screen moments over the speaker (the voice keeps playing). `card` = big word lines + sticker,
  `site` = a tall 1080-wide page capture slides up and scrolls (capture with `npx hyperframes capture` or a
  browser screenshot), `grid` = 9 images pop in 3x3 (real examples: the creator's own videos, real products).
  Custom beats (an install walkthrough, a "machine" turning raw clips into an edit) are written into build.py by hand.
- `cuts`: camera cuts in the plate; they get a punch-in whip and word groups never run across them.
- `music`: instrumental only, ≥ 20 dB under the voice (0.065 is a safe start). `grade`: true = the bundled
  muted-editorial grade (`templates/grade.json`), false = none, or an object with your own grade.

## Rules (the style lives here)

- **Each word once.** Never repeat a phrase to fill space. 1-3 words per moment.
- **Readable, never overlapping.** Words never overlap or run together; neighbours alternate red/cream and
  horizontal/vertical so they read as separate words. At most 5 % of a word may sit behind the speaker (the
  contour tuck excepted). If a word won't fit readable, shorten it or cut a word. `check.py` enforces this.
- **Liquid.** The longest word runs vertical down the widest side column, the others share the top band; feet follow
  the contour, tops sit on the frame edge; fade 75 % → 20 % toward the body with a colour ramp; no extrusion.
- **On the cue word (HARD).** Every full-screen beat starts ON the word that brings it ("universidad" brings the
  students), looked up in words.json, never at a shot-list window, board time or camera cut. Each beat has `"cue"`;
  `check.py` fails a beat that lands before its cue or has none. Steps inside a beat (a second logo, a number) get
  their own cue too (`r1_at`, `views_at`, `money_at` on `compare`).
- **Glued letters.** Letters touch edge to edge (ink bounds, `LIQUID_GAP` 0) and every other letter is a shade lighter
  so thin letters still read. Every single word pours in the top band (min depth 560 px); side columns read as poles.
- **Full-screen beats:** `broll` (photo/clip; rotating slab / circle / split / punch entrances, word + line above,
  sticker; `frame169` shows a 16:9 clip whole with MG above and below; `fit`/`z0`/`z1`/`origin` for screenshot moves),
  `bigicon` (a logo slams in with rings + sparkles in its own `accent` colour, no rays), `compare` (two platforms
  stacked, money counts up). Videos are always their own timed element, never nested in a timed div.
- **Every second.** Something new at least every 1.5 s: a word, an icon entrance, a beat, a whip. The hook is the
  densest part. `check.py` warns over 1.5 s and fails over 2.5 s.
- **Icons are big and alive.** Up to ~half the screen, never on the face (they may sit on the chest/hoodie), enter from
  off-frame, wobble and squash the whole time, fly out at the end. Illustrate concrete lines with real material
  (logos, screenshots, the creator's own clips) before generic stickers. No emoji.
- **Safe zone.** Icons stay above y 1520 so the TikTok caption never covers them.
- **Look before you push.** Board first, render after the yes.

## Optional: generated stickers and animation (costs credits)

Bundled stickers + code FX are free and are the default. Only if the user asks for custom stickers:

- **Stickers (GPT Image 2.6 via the `higgsfield-generate` skill / Higgsfield CLI).** Before generating, say how many
  images, the model and that it spends their Higgsfield credits, and wait for a clear yes. Prompt pattern:
  "flat 2D cartoon sticker of <thing>, thick black outlines, white sticker border, bold flat colours, transparent
  background". Save as `$P/assets/icons/<name>.png`.
- **Animation (Kling via Higgsfield).** Expensive: one paid video per sticker. Never start it without a separate,
  explicit yes that names the number of clips and that it spends credits. Pipeline: composite the sticker on solid
  green, animate 5 s on green with a fixed camera ("bouncy squash and stretch, same flat style, background stays pure
  green"), then key it: `ffmpeg -i raw.mp4 -vf "chromakey=0x00FF00:0.18:0.06,despill=type=green:mix=0.6,format=yuva420p"
  -c:v libvpx-vp9 -pix_fmt yuva420p -b:v 3M -an $P/assets/anim/<name>.webm`. build.py uses `assets/anim/<name>.webm`
  automatically when it exists. If credits run out or a job fails, stop and ask; don't retry on a pricier model.

## Files

- `tools/setup.sh` checks deps, compiles `segmask`, makes the default SFX (`~/.cache/liquid-editorial/sfx`)
- `tools/matte.sh`, `segmask.swift`, `stabilize_mask.py`: plate, matte, cut-out
- `tools/words.py`, `plan.py`: transcript and plan skeleton
- `tools/liquid.py`: the layout (fontTools warp)
- `tools/build.py`, `check.py`, `board.py`: HyperFrames build, rule gate, snapshot board
- `tools/make_sfx.sh`: license-free synthesized pop/thud/whoosh/swipe/boom/riser (replace with your own, same names)
- `templates/stickers/*.svg`, `templates/grade.json`, `assets/fonts/unbounded-900.woff2` (SIL OFL 1.1)

## Thumbnail (cover): every video, after the final render (HARD)

Every finished video gets a designed thumbnail made with the `higgsfield-youtube-thumbnail` skill (Higgsfield CLI);
never ship a raw frame as the cover. Run it once the final render is approved, before scheduling.
- Ratio `9:16` for Shorts / Reels / TikTok covers (faces in the upper two-thirds); add a `16:9` version only for a
  long-form YouTube upload.
- Reference images: the speaker's own face (a clean, sharp frame from the plate, eyes open) plus any real logo the
  video is about. The concept must be truthful to the video: the same hook, numbers and names, nothing invented.
- Keep the TikTok/IG UI zones clear: no text in the bottom ~25 % or behind the right-side buttons.
- Look at every variant before using it; pick one, save it next to the render as `cover.jpg` (1080x1920), and pass it
  as the post's cover/thumbnail when scheduling.
- Creator-specific settings (credit budget, model, where the cover goes) live in `LOCAL.md`.
