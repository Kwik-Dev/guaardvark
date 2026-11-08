#!/usr/bin/env python3
"""Render a scroll-through video of a rendered HTML report, with captions.

Input: a presentation JSON (see references/presentation.schema.json):

    {
      "page":        "/tmp/report_full.png",   page rendered at deviceScaleFactor 2
      "html":        "docs/report.html",       the source page, for titles + phase chips
      "out":         "docs/report.mp4",
      "content_end": 29356,                    last non-background row of `page` (px)
      "lang":        "en",                     "en" | "ja" (affects only the font stack)
      "intro":  { "title": "...", "sub": ["...", "..."], "rule": true,
                  "meta": ["...", "..."], "tag": "..." },
      "outro":  { "heading": "...", "rows": [["LABEL", "text"], ...], "tag": "..." },
      "beats":  [ { "index": 12, "caption": "..." }, ... ]   index = 0-based timeline entry
    }

The beat offsets are NOT eyeballed: each timeline card carries a phase chip painted in a
known colour, and this script finds those chips in the page bitmap. Every caption therefore
lands on the card it describes, at any text length or zoom.

    python3 make_video.py presentation.json [--dry-run]
"""
import argparse
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None

W, H = 1920, 1080
CROPH = 1350                       # 16:9 crop from a 2400 px-wide (1200 css @2x) page
HOLD, TRANS, DRIFT = 3.1, 1.15, 34
INTRO_S, OUTRO_S = 4.2, 7.0
FPS = 25

# Phase chip colours, in both report variants. Used to locate each card.
CHIP_COLOURS = [
    (0x3b, 0x6e, 0xa5), (0x7a, 0x4f, 0xb5), (0x1f, 0x7a, 0x5c), (0xa8, 0x60, 0x2a),
    (0x2a, 0x6f, 0x8f), (0xa3, 0x3b, 0x3b), (0x7a, 0x6a, 0x25), (0x55, 0x55, 0x55),
]
# The upstream CHIP_COLOURS list is the example report's palette. Chip detection
# matches exact RGB, so a report with its own phaseColours finds zero chips and
# every caption anchors at y=0. Read the palette the report actually used.
def _report_chip_colours(report_json="docs/journey/report.json"):
    import json as _json
    try:
        with open(report_json, encoding="utf-8") as fh:
            phases = _json.load(fh).get("phaseColours") or {}
    except Exception:
        return CHIP_COLOURS
    cols = []
    for value in phases.values():
        h = value.lstrip("#")
        if len(h) == 6:
            cols.append((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))
    return cols or CHIP_COLOURS


CHIP_COLOURS = _report_chip_colours()

PHASE_COLOUR = {
    # ja
    "基盤": "#3b6ea5", "絵柄": "#7a4fb5", "LoRA学習": "#1f7a5c", "RunPod": "#a8602a",
    "シーン生成": "#2a6f8f", "表示ずれ": "#a33b3b", "監査": "#7a6a25", "復旧": "#555555",
    # en
    "Foundation": "#3b6ea5", "Art direction": "#7a4fb5", "LoRA training": "#1f7a5c",
    "RunPod detour": "#a8602a", "Scene renders": "#2a6f8f", "Framing hunt": "#a33b3b",
    "Audit & insight": "#7a6a25", "Recovery": "#555555",
}

_FONT_CACHE = {}
_DEJAVU = "/usr/share/fonts/truetype/dejavu"
FONT_CANDIDATES = {
    # macOS first (unchanged upstream behaviour), then Linux: this box has DejaVu
    # and none of the Apple faces, and the loader raises OSError otherwise.
    "ja": ["/System/Library/Fonts/ヒラギノ角ゴシック W{weight}.ttc",
           "/Library/Fonts/Arial Unicode.ttf",
           f"{_DEJAVU}/DejaVuSans.ttf"],
    "en": ["/System/Library/Fonts/ヒラギノ角ゴシック W{weight}.ttc",
           "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
           "/Library/Fonts/Arial Unicode.ttf",
           f"{_DEJAVU}/DejaVuSans-Bold.ttf",
           f"{_DEJAVU}/DejaVuSans.ttf"],
}


def font(size, weight="W6", lang="en"):
    key = (weight, lang)
    if key not in _FONT_CACHE:
        path = None
        for cand in FONT_CANDIDATES.get(lang, FONT_CANDIDATES["en"]):
            c = cand.format(weight=weight)
            if os.path.exists(c):
                path = c
                break
        if path is None:
            out = subprocess.run(["find", "/System/Library/Fonts", "-maxdepth", "1",
                                  "-name", f"*{weight}.ttc", "-print0"],
                                 capture_output=True, text=True).stdout.split("\0")
            out = [x for x in out if x.strip()]
            path = out[0] if out else "/Library/Fonts/Arial Unicode.ttf"
        _FONT_CACHE[key] = path
    return ImageFont.truetype(_FONT_CACHE[key], size)


# ---------------------------------------------------------------- page analysis

def find_chips(page):
    """y of the first pixel row of every phase chip, in document order."""
    import numpy as np
    a = np.asarray(page.convert("RGB"))
    sub = a[:, 200:1100]

    def maxrun(row):
        best = cur = 0
        for v in row:
            cur = cur + 1 if v else 0
            if cur > best:
                best = cur
        return best

    mask = np.zeros(len(sub), bool)
    for c in CHIP_COLOURS:
        m = (sub[:, :, 0] == c[0]) & (sub[:, :, 1] == c[1]) & (sub[:, :, 2] == c[2])
        mask |= np.apply_along_axis(maxrun, 1, m) >= 16      # solid block, not a 3px rule
    rows = np.where(mask)[0]
    bands = []
    for y in rows:
        if bands and y - bands[-1][1] <= 6:
            bands[-1][1] = y
        else:
            bands.append([y, y])
    return [b[0] for b in bands if 30 <= b[1] - b[0] <= 62]


def content_height(page):
    import numpy as np
    a = np.asarray(page.convert("L"))
    rows = np.where(a.min(axis=1) < 240)[0]
    return int(rows[-1]) if len(rows) else page.height


def entries_from_html(path):
    """(time, title, phase) for each timeline card, in document order."""
    import re
    h = open(path, encoding="utf-8").read()
    pair = re.findall(r'<div class="t">([^<]+)</div>.*?<h3>(.*?)</h3>', h, re.S)
    phases = re.findall(r'<span class="chip" style="--c:[^"]+">([^<]+)</span>', h)
    out = []
    for i, (t, ti) in enumerate(pair):
        out.append({
            "t": t.strip(),
            "title": re.sub("<[^>]+>", "", ti).strip(),
            "phase": phases[i] if i < len(phases) else "",
        })
    return out


# ---------------------------------------------------------------- cards

def ease(t):
    return t * t * (3 - 2 * t)


def caption_card(text, colour, lang):
    f_cap = font(37 if lang == "en" else 41, "W6", lang)
    pad, line_h, maxw = 24, 52, 1560
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if probe.textlength(cur + ch, font=f_cap) > maxw:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    bw = int(max(probe.textlength(l, font=f_cap) for l in lines)) + pad * 2 + 14
    bh = len(lines) * line_h + pad * 2 - 8
    card = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=12, fill=(18, 22, 26, 232))
    d.rounded_rectangle([0, 0, 6, bh - 1], radius=3, fill=colour)
    for i, l in enumerate(lines):
        d.text((pad + 10, pad - 6 + i * line_h), l, font=f_cap, fill=(245, 247, 249, 255))
    return card


def intro_card(cfg, lang):
    f_title = font(92 if lang == "ja" else 88, "W6", lang)
    f_sub = font(33, "W3", lang)
    f_tag = font(22, "W6", lang)
    im = Image.new("RGB", (W, H), (14, 17, 20))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 6], fill=(0x3b, 0x6e, 0xa5))
    d.text((110, 258), cfg.get("title", ""), font=f_title, fill=(250, 250, 248))
    y = 428
    for line in cfg.get("sub", []):
        d.text((112, y), line, font=f_sub, fill=(170, 180, 190))
        y += 58
    if cfg.get("rule"):
        d.line([112, y + 30, 700, y + 30], fill=(70, 80, 92), width=2)
        y += 60
    for line in cfg.get("meta", []):
        d.text((112, y), line, font=f_sub, fill=(200, 208, 216))
        y += 58
    d.text((112, H - 90), cfg.get("tag", ""), font=f_tag, fill=(110, 120, 132))
    return im


def outro_card(cfg, lang):
    f_head = font(24, "W6", lang)
    f_label = font(22, "W6", lang)
    f_row = font(30, "W3", lang)
    im = Image.new("RGB", (W, H), (14, 17, 20))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 6], fill=(0x1f, 0x7a, 0x5c))
    d.text((110, 150), cfg.get("heading", ""), font=f_head, fill=(120, 132, 144))
    y = 250
    for label, text in cfg.get("rows", []):
        d.text((110, y), label, font=f_label, fill=(0x6f, 0xbf, 0x9f))
        first = text[:88]
        d.text((110, y + 40), first, font=f_row, fill=(225, 230, 236))
        if len(text) > 88:
            d.text((110, y + 78), text[88:], font=f_row, fill=(225, 230, 236))
        y += 150
    d.text((112, H - 90), cfg.get("tag", ""), font=f_tag_light(lang), fill=(110, 120, 132))
    return im


def f_tag_light(lang):
    return font(22, "W6", lang)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("presentation")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = json.load(open(args.presentation, encoding="utf-8"))
    lang = cfg.get("lang", "en")
    page = Image.open(cfg["page"]).convert("RGB")
    cropw = page.width
    scale = cropw / 2400.0                      # page is normally 1200 css px @2x
    croph = int(round(cropw * 9 / 16))
    anchor = int(round(190 * scale))
    drift = int(round(DRIFT * scale))
    end = cfg.get("content_end") or content_height(page)
    maxy = max(0, end - croph)

    chips = find_chips(page)
    entries = entries_from_html(cfg["html"])
    if len(chips) != len(entries):
        print(f"WARNING: {len(chips)} chips vs {len(entries)} cards — offsets may be wrong",
              file=sys.stderr)
    for i, e in enumerate(entries):
        e["chip"] = chips[i] if i < len(chips) else 0

    def beat_y(idx):
        return max(0, min(maxy, entries[idx]["chip"] - anchor))

    beats = cfg["beats"]
    caps = {}
    for k, b in enumerate(beats):
        e = entries[b["index"]]
        colour = PHASE_COLOUR.get(e["phase"], "#3b6ea5")
        caps[k] = caption_card(b["caption"], colour, lang)

    # keyframe plan: (duration, y_from, y_to, caption key or None)
    plans = [(INTRO_S, 0, 0, None)]
    prev = beat_y(beats[0]["index"])
    for k, b in enumerate(beats):
        y = beat_y(b["index"])
        if k:
            plans.append((TRANS, prev, y, None))
        plans.append((HOLD, y, min(maxy, y + drift), k))
        prev = min(maxy, y + drift)
    plans.append((OUTRO_S, prev, prev, None))

    plan = []
    prev_cap = None
    for si, (dur, y0, y1, ck) in enumerate(plans):
        n = max(1, int(round(dur * FPS)))
        for i in range(n):
            p = i / n
            y = y0 + (y1 - y0) * ease(p)
            if ck is not None:
                plan.append((y, ck, min(1.0, i / (0.18 * FPS))))
                prev_cap = ck
            else:
                plan.append((y, prev_cap, 1.0 if prev_cap is not None else 0.0))

    total = sum(p[0] for p in plans)
    print(f"{len(entries)} cards · {len(chips)} chips · {len(beats)} captioned beats · "
          f"{total:.1f}s · {len(plan)} frames")
    for k, b in enumerate(beats):
        e = entries[b["index"]]
        print(f"  {e['t']}  y={beat_y(b['index']):6d}  {e['title'][:58]}")
    if args.dry_run:
        return

    intro = intro_card(cfg.get("intro", {}), lang)
    outro = outro_card(cfg.get("outro", {}), lang)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "medium", "-crf", "21",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", cfg["out"]]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    barw = W - 220
    nf = len(plan)
    for i, (y, ck, a) in enumerate(plan):
        if i < INTRO_S * FPS:
            fr = intro
        elif i >= nf - OUTRO_S * FPS:
            fr = outro
        else:
            yy = int(y)
            fr = page.crop((0, yy, cropw, yy + croph)).resize((W, H), Image.LANCZOS)
            d = ImageDraw.Draw(fr)
            d.rectangle([110, 30, 110 + barw, 33], fill=(226, 230, 234))
            d.rectangle([110, 30, 110 + int(barw * i / nf), 33], fill=(0x3b, 0x6e, 0xa5))
            if ck is not None:
                c = caps[ck]
                box = (96, H - c.height - 96)
                if a < 1.0:
                    c2 = c.copy()
                    c2.putalpha(c.split()[3].point(lambda v: int(v * a)))
                    fr.paste(c2, box, c2)
                else:
                    fr.paste(c, box, c)
            fr = fr.convert("RGB")
        proc.stdin.write(fr.tobytes())
        if i % 250 == 0:
            print(f"  frame {i}/{nf}", flush=True)
    proc.stdin.close()
    proc.wait()
    print("wrote", cfg["out"], os.path.getsize(cfg["out"]), "bytes")


if __name__ == "__main__":
    main()
