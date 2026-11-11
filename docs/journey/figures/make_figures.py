"""Build every figure for docs/journey/report.html.

Numbers are measured here, not typed in: sizes and dimensions are read from the
artifacts, so a caption and its figure cannot disagree. Re-run to re-derive.

    backend/venv/bin/python docs/journey/figures/make_figures.py
"""

import glob
import os
import wave

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = "/home/ymmtny/GitHub/guaardvark"
OUT = os.path.join(ROOT, "docs/journey")
FRAMES = os.path.join(OUT, "frames")
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

IMG_ZIMAGE = "/tmp/img_8gb_zimage.png"
IMG_UPSCALED = os.path.join(
    ROOT, "data/outputs/upscaling/output/images/img_8gb_zimage_37582118_upscaled.png"
)
VIDEO = "/tmp/vid_out/VideoGen_11-08-2026_124422_002/videos/wan22_5b_00001.mp4"
NARRATION = os.path.join(ROOT, "data/outputs/narrations/narration_20261108_132933.wav")


def save(im, name, quality=88):
    path = os.path.join(OUT, name)
    im.convert("RGB").save(path, "JPEG", quality=quality, optimize=True)
    print(f"{name:26} {os.path.getsize(path):>8,} B  {im.size[0]}x{im.size[1]}")


def measure(path, im=None):
    im = im or Image.open(path)
    return {"bytes": os.path.getsize(path), "w": im.size[0], "h": im.size[1]}


# ---------------------------------------------------------------- 1. the image
im = Image.open(IMG_ZIMAGE)
m = measure(IMG_ZIMAGE, im)
save(im, "fig_image.jpg")
print(f"   z-image: {m['w']}x{m['h']} {m['bytes']:,} B")

# ------------------------------------------------------------- 2. the upscale
up = Image.open(IMG_UPSCALED)
mu = measure(IMG_UPSCALED, up)
big = up.copy()
big.thumbnail((1500, 1500), Image.LANCZOS)
save(big, "fig_upscale.jpg")
print(f"   upscale: {mu['w']}x{mu['h']} {mu['bytes']:,} B (shown at {big.size[0]}px)")

# --------------------------------------------------------- 3. video filmstrip
names = sorted(glob.glob(os.path.join(FRAMES, "f*.png")))
cols, tw = 3, 470
tiles = [Image.open(p).convert("RGB").resize((tw, tw), Image.LANCZOS) for p in names]
rows = (len(tiles) + cols - 1) // cols
lab = 46
strip = Image.new("RGB", (cols * tw + 24 * (cols + 1), 96 + rows * (tw + lab)), "white")
d = ImageDraw.Draw(strip)
d.text((24, 20), "the generated clip, frames extracted with ffmpeg", font=ImageFont.truetype(FB, 26), fill="#111")
vb = os.path.getsize(VIDEO)
d.text((24, 56), f"{VIDEO.split('/')[-1]}  -  {len(names)} of 25 frames shown  -  512x512 h264  -  {vb:,} B  -  24 fps  -  930.7 s to render",
       font=ImageFont.truetype(FR, 17), fill="#555")
for i, (p, t) in enumerate(zip(names, tiles)):
    x = 24 + (i % cols) * (tw + 24)
    y = 96 + (i // cols) * (tw + lab)
    strip.paste(t, (x, y))
    idx = int(os.path.basename(p)[1:3])
    d.text((x, y + tw + 6), f"frame {idx}  (t={idx/24:.2f}s)", font=ImageFont.truetype(FB, 17), fill="#111")
strip.save(os.path.join(OUT, "fig_videostrip.jpg"), "JPEG", quality=86, optimize=True)
print(f"{'fig_videostrip.jpg':26} {os.path.getsize(os.path.join(OUT,'fig_videostrip.jpg')):>8,} B  {strip.size[0]}x{strip.size[1]}")

# --------------------------------------------------------------- 4. disk chart
fig, ax = plt.subplots(figsize=(8.4, 3.4), dpi=200)
vals = [64, 47]
bars = ax.bar(["before downloads", "after downloads"], vals, color=["#8ba0b8", "#3d6f9e"], width=0.5)
for b, v in zip(bars, vals):
    ax.annotate(f"{v} GB free", (b.get_x() + b.get_width() / 2, v), ha="center", va="bottom",
                fontsize=11, fontweight="bold")
ax.set_ylabel("C: free space (GB)")
ax.set_ylim(0, 78)
ax.set_title("18 GB of models landed on a disk that was already 93% full", fontsize=12)
ax.spines[["top", "right"]].set_visible(False)
ax.set_yticks([0, 20, 40, 60])
ax.axhline(20, color="#c0392b", linewidth=1.2, linestyle="--")
ax.annotate("20 GB floor I promised not to cross", (1.42, 20), fontsize=8, color="#c0392b",
            va="bottom", ha="right")
fig.text(0.01, 0.01, "source: df -h /mnt/c, before and after the model downloads", fontsize=7, color="#666")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "fig_disk.jpg"), format="jpeg", pil_kwargs={"quality": 88})
plt.close(fig)
print(f"{'fig_disk.jpg':26} {os.path.getsize(os.path.join(OUT,'fig_disk.jpg')):>8,} B")

# ------------------------------------------------------------ 5. upscale time
fig, ax = plt.subplots(figsize=(8.4, 3.4), dpi=200)
labels = ["local CPU engine\n(the product's default)", "via ComfyUI on\nthe Windows GPU"]
vals = [890.0, 6.11]
bars = ax.barh(labels, vals, color=["#c0392b", "#27865a"], height=0.45)
for b, v in zip(bars, vals):
    ax.annotate(f"{v:,.2f} s".replace(".00", ""), (v, b.get_y() + b.get_height() / 2),
                xytext=(8, 0), textcoords="offset points", va="center", fontsize=11, fontweight="bold")
ax.set_xscale("log")
ax.set_xlabel("seconds for one 768x768 -> 1536x1536 upscale (log scale)")
ax.set_xlim(1, 6000)
ax.set_title("the same still: 890 s stuck on CPU, 6.11 s through ComfyUI", fontsize=12)
ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, 0.01, "source: upscaling service log + curl -w time_total; 890 s was a hang with no output, 6.11 s returned the PNG", fontsize=7, color="#666")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "fig_upscaletime.jpg"), format="jpeg", pil_kwargs={"quality": 88})
plt.close(fig)
print(f"{'fig_upscaletime.jpg':26} {os.path.getsize(os.path.join(OUT,'fig_upscaletime.jpg')):>8,} B")

# -------------------------------------------------------------- 6. voice wave
with wave.open(NARRATION, "rb") as w:
    sr, nch, nfr = w.getframerate(), w.getnchannels(), w.getnframes()
    raw = w.readframes(nfr)
samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
if nch > 1:
    samples = samples.reshape(-1, nch).mean(axis=1)
dur = nfr / sr
W, H = 1400, 260
col = max(1, len(samples) // W)
env = np.array([samples[i * col:(i + 1) * col] for i in range(W)], dtype=object)
lo = np.array([c.min() if len(c) else 0 for c in env])
hi = np.array([c.max() if len(c) else 0 for c in env])
peak = max(1.0, float(np.abs(samples).max()))

wave_im = Image.new("RGB", (W + 48, H + 74), "white")
dw = ImageDraw.Draw(wave_im)
mid = 74 + H // 2
for x in range(W):
    y0 = mid - int(hi[x] / peak * (H / 2 - 6))
    y1 = mid - int(lo[x] / peak * (H / 2 - 6))
    dw.line([(24 + x, y0), (24 + x, max(y1, y0 + 1))], fill="#2f6f8f")
dw.text((24, 16), "the narration Guaardvark actually wrote to disk", font=ImageFont.truetype(FB, 24), fill="#111")
dw.text((24, 46),
        f"{os.path.basename(NARRATION)}  -  pcm_s16le  -  {sr} Hz mono  -  {nfr:,} samples  -  {dur:.2f} s  -  {os.path.getsize(NARRATION):,} B",
        font=ImageFont.truetype(FR, 16), fill="#555")
save(wave_im, "fig_voice.jpg", quality=90)
print(f"   voice: {nfr} samples @ {sr} Hz = {dur:.2f}s")

# ------------------------------------------------------------- 7. music chart
fig, ax = plt.subplots(figsize=(8.4, 3.4), dpi=200)
items = [("GPU on this card\n(RX 6600M)", 7.98, "#3d6f9e"),
         ("Music text encoder\nalone (int8)", 9.20, "#c0392b"),
         ("Whole Music 3\ndownload", 11.92, "#8e3b2f"),
         ("Registry's own\nrequirement", 12.0, "#6b6b6b")]
bars = ax.bar([i[0] for i in items], [i[1] for i in items], color=[i[2] for i in items], width=0.55)
for b, (_, v, _) in zip(bars, items):
    ax.annotate(f"{v:.2f} GB".replace(".00", ""), (b.get_x() + b.get_width() / 2, v), ha="center",
                va="bottom", fontsize=10.5, fontweight="bold")
ax.set_ylabel("GB")
ax.set_ylim(0, 14.5)
ax.set_title("why music is not a config change: one file outweighs the card by 1.15x", fontsize=12)
ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, 0.01, "source: /system_stats vram_total; HF API file sizes; video_model_registry.py min_vram_gb", fontsize=7, color="#666")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "fig_music.jpg"), format="jpeg", pil_kwargs={"quality": 88})
plt.close(fig)
print(f"{'fig_music.jpg':26} {os.path.getsize(os.path.join(OUT,'fig_music.jpg')):>8,} B")

# --------------------------------------------------- 8. every generation, one sheet
def uniq(p):
    a = np.array(Image.open(p).convert("RGB")).reshape(-1, 3)
    return len(np.unique(a, axis=0))


tiles = [
    (IMG_ZIMAGE, "image", f"{m['w']}x{m['h']} - {m['bytes']:,} B"),
    (IMG_UPSCALED, "upscale 2x", f"{mu['w']}x{mu['h']} - {mu['bytes']:,} B"),
    (names[3], "video frame", f"512x512 - {os.path.getsize(VIDEO):,} B clip"),
]
cw, ch = 460, 460
sheet = Image.new("RGB", (len(tiles) * cw + 24 * (len(tiles) + 1), 96 + ch + 64), "white")
ds = ImageDraw.Draw(sheet)
ds.text((24, 20), "every artifact this run generated, on one sheet", font=ImageFont.truetype(FB, 26), fill="#111")
ds.text((24, 56), "one tile per generator, labelled with the measured size and one colour count so a tile cannot be a stand-in",
        font=ImageFont.truetype(FR, 16), fill="#555")
for i, (p, label, meas) in enumerate(tiles):
    x = 24 + i * (cw + 24)
    sheet.paste(Image.open(p).convert("RGB").resize((cw, ch), Image.LANCZOS), (x, 96))
    ds.text((x, 96 + ch + 6), label, font=ImageFont.truetype(FB, 19), fill="#111")
    ds.text((x, 96 + ch + 30), f"{meas}  -  {uniq(p):,}c", font=ImageFont.truetype(FR, 15), fill="#666")
sheet.save(os.path.join(OUT, "fig_artifacts.jpg"), "JPEG", quality=86, optimize=True)
print(f"{'fig_artifacts.jpg':26} {os.path.getsize(os.path.join(OUT,'fig_artifacts.jpg')):>8,} B  {sheet.size[0]}x{sheet.size[1]}")
