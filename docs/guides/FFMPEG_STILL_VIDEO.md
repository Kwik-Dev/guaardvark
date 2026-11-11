# FFmpeg Still Video (stills → clips with camera moves)

Guaardvark can turn still images into movie clips using **ffmpeg** — no GPU, no AI
model, and crucially the artwork is **never re-rendered**. Only the *camera* moves (or
the frame is held still), so there is **zero distortion and zero color change**. This
is ideal for picture-book thumbnails, infographics, or anything that must stay
pixel-perfect — where Image-to-Video (I2V) would re-imagine the image.

![FFmpeg mode in the Video Generator](../img/2026-09-01-10-09-36.png)

## Three motion patterns

| Key | Pattern | UI label | Behavior |
|---|---|---|---|
| `static` | Static | **A · Static** | Holds the image still for the duration (pixel-perfect, no movement). |
| `ken_burns_zoom` | Ken Burns zoom | **B · Zoom** | Slow camera push-in (zoom) — camera moves, artwork untouched. |
| `ken_burns_pan` | Ken Burns pan | **C · Pan** | Slow left-to-right camera pan — camera moves, artwork untouched. |

All three use ffmpeg's `scale`/`crop`/`zoompan` filters, which crop-and-scale the source
rather than regenerating it.

## Output framing — no distortion, no upscaling

Every clip is produced at the chosen resolution with the image **fitted inside the
frame**: small images keep their native size (they are **never** upscaled), images
larger than the frame are scaled down, proportions always preserved, centered on a
**black** background. **Transparent PNGs are flattened onto black**, so fully
transparent regions come out black (not white) — handy for logos and cut-out artwork
without ugly white edges.

Framing modes (FFmpeg settings in the UI; `--framing` on the CLI):

| Mode | CLI value | Behavior |
|---|---|---|
| **Letterbox** (default) | `fit` | Keep the image size (never upscaled), centered on black. |
| **Zoom to fill** | `cover` | Scale the image to cover the whole frame and center-crop the overflow. |
| **Match image** | `native` | Output video size = the image's own size, clamped to a **min** (`--min-size`, e.g. `480x270`) and a **max** (the Resolution setting). |

## Focus point

For **Zoom** (and the fixed axis of **Pan**), you can pick the **focus point** the
camera keeps centered on while zooming — a `0.0–1.0` fraction of the image. Default is
`0.5, 0.5` (**center**). e.g. `focus-x 0.7, focus-y 0.3` (`--focus-x` / `--focus-y` on the
CLI) keeps the zoom centered on the upper-right of the frame — useful for keeping a
character in shot while the camera moves.

## Pan directions

The **Pan** pattern can travel in any direction:
- `left-to-right` (default), `right-to-left`, `top-to-bottom`, `bottom-to-top`.
- `random` — picks a **different** direction per image, for variety across a batch.
- Set with `pan_direction` (API / UI / `--pan-direction` in the CLI).

## Where to use it

### Web UI (`/video`)
1. Under **Create Video**, click the **FFmpeg** toggle (🎬 icon, next to the Image icon).
   FFmpeg mode hides all AI model settings — no model is needed.
2. **Upload / drag images** (or pick from the image gallery).
3. Choose a **motion pattern** (A · Static / B · Zoom / C · Pan).
4. Set **duration** (2–10 s), **FPS** (24/25/30) and **resolution** (480p/720p/1080p),
   and a **framing mode** (Letterbox / Zoom to fill / Match image).
5. Click **Generate FFmpeg Clips** — results return instantly and each clip is saved to
   the **Media Library** (under Videos) with a **Download** link.

### CLI (`scripts/ffmpeg_stills.py`)
```bash
python3 scripts/ffmpeg_stills.py images/*.png --pattern ken_burns_zoom --duration 5 \
  --fps 25 --width 1280 --height 720 --out output_dir
```

Framing on the CLI: `--framing fit|cover|native` and `--min-size 480x270` (for `native`).

### API
```bash
curl -X POST http://localhost:5055/api/batch-video/ffmpeg/stills \
  -H 'Content-Type: application/json' \
  -d '{
    "image_paths": ["data/uploads/Images/img_0.png"],
    "pattern": "ken_burns_zoom",
    "duration_s": 5, "fps": 25, "width": 1280, "height": 720,
    "focus_x": 0.5, "focus_y": 0.5
  }'
```

## After generating
Each clip is registered as a **Document** under `data/uploads/Videos/FFmpeg/<batch>/`, so
it shows up in the **Files** page and the **Media Library**. Drop the clips into the
**Video Editor** (they're proper `video` clips, so **Plan** works), add your music, and
**Render** the final video. Captions for those clips are covered in
[`VIDEO_EDITOR.md`](VIDEO_EDITOR.md) section 10.

## Why not I2V?
Image-to-Video animates the image, so it can warp shapes and shift colors. FFmpeg still
video instead moves only the camera, preserving the artwork exactly. For anything that
must stay pixel-perfect (picture-book pages, logos, infographics), use **FFmpeg**; use
**I2V** only when you actually want the picture to change.
