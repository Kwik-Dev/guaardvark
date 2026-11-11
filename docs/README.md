# Guaardvark docs

Install instructions live in [`../INSTALL.md`](../INSTALL.md). Everything else is
here, in four buckets:

```
docs/
├── AGENT_MENTAL_MODEL.md  ARCHITECTURE.md  EXTENSIONS.md     upstream's pages,
├── HARDWARE.md  interface.md  mcp.md                          same paths, kept
│                                                             flat on purpose
├── guides/     feature how-tos: cast, audio, video, music video, CLI clients, models
├── dev/        specs, plans and diagrams: CLI spec/plan, generation diagram,
│               Interconnector, fork git workflow, handoffs/
├── platforms/  one page per OS or topology: macos, wsl, windows-comfyui-8gb(+models)
├── cloud/      GPU-service pages, OS-neutral: runpod-lora-training(+issues), cloud-plus
├── i18n/ja/    Japanese guides and the RunPod LoRA memo
└── img/ media/ screenshots/ journey/ film-crew-scripts/ skills/    assets, not pages
```

## Start here

- [`../INSTALL.md`](../INSTALL.md) — install; then `./start.sh --test`
- [`HARDWARE.md`](HARDWARE.md) — will my machine run it?
- [`guides/GUAARDVARK_GUIDE.md`](guides/GUAARDVARK_GUIDE.md) — what a normal day looks like
- [`guides/MODEL_SIZES.md`](guides/MODEL_SIZES.md) — what a full install downloads, and where it appears in the UI

Platform: [macOS](platforms/macos.md) · [WSL2](platforms/wsl.md) ·
[Windows ComfyUI on an 8 GB card](platforms/windows-comfyui-8gb.md) — each page
says what differs (port 5055, host-only ComfyUI, no GPU passthrough) and where the
local trainer gives out.

Training on a cloud GPU: [`cloud/runpod-lora-training.md`](cloud/runpod-lora-training.md)
runs identically from Linux, macOS or WSL. Spend money only after
`backend/venv/bin/python plugins/runpod_lora_trainer/preflight.py --image <tag> --smoke`.

## Buckets

**[`guides/`](guides/)** — one page per thing a person does: character LoRAs,
audio and the Audio Studio, the video editor, FFmpeg stills-to-clips, music
videos, CLI clients, the screenshot tour, the Last Spark recipe.

**[`dev/`](dev/)** — [`CLI_SPEC.md`](dev/CLI_SPEC.md) and
[`CLI_PLAN.md`](dev/CLI_PLAN.md) (with `cli/` code and CI pointing at them),
[`GENERATION_DIAGRAM.md`](dev/GENERATION_DIAGRAM.md),
[`Interconnector.md`](dev/Interconnector.md), the fork's
[`git-workflow-sequence.md`](dev/git-workflow-sequence.md), and
[`handoffs/`](dev/handoffs/).

**[`platforms/`](platforms/)** · **[`cloud/`](cloud/)** · **[`i18n/ja/`](i18n/ja/)** — as in the tree above.

A generated run report lives at [`journey/report.html`](journey/report.html);
its figures and JSON are beside it.

## Conventions

- **Upstream's six pages keep their flat paths and ALL_CAPS/lowercase names.**
  Moving or renaming them would turn every upstream merge into a conflict. Edit
  them only when a fork change genuinely changes what they say.
- **Fork-only pages go in a bucket**, named after the page's subject, not the OS.
  Same filename as before the move, so history and cross-references stay readable.
- **One page per feature, not two.** FFmpeg stills live in
  [`guides/FFMPEG_STILL_VIDEO.md`](guides/FFMPEG_STILL_VIDEO.md) (patterns, framing,
  focus, pan, CLI and API); captions for the same clips live in
  [`guides/VIDEO_EDITOR.md`](guides/VIDEO_EDITOR.md) section 10. A second page on
  either topic is a bug, not a variant.
- **Moved pages from earlier reorganisations leave a stub** (`MACOS.md`,
  `WSL_SETUP.md`, `WINDOWS_COMFYUI_8GB*.md`, `RunPod_LoRA_training*.md`,
  `CLOUD_PLUS.md`) so links in issues, commits and chat keep resolving. Delete a
  stub once `grep -r "<name>.md" .` finds nothing.
