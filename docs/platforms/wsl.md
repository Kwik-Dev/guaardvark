# Guaardvark on WSL2 — setup guide, with RunPod LoRA training

A walk-through for the common Windows box: you work in WSL2, Guaardvark runs
inside it, and heavy GPU work (LoRA training) goes to RunPod because the WSL box
is CPU-only or has a card too small to train on.

Verified against Ubuntu 22.04.4 on WSL2 (kernel `6.6.87.2-microsoft-standard-WSL2`,
systemd as PID 1), Guaardvark `3.3.0` from the `Kwik-Dev` fork on `cloud-plus`,
Docker Desktop engine `29.9.2`, and **no NVIDIA passthrough** in WSL
(`/usr/lib/wsl/lib` has the D3D libs but no `nvidia-smi`, `/proc/driver/nvidia`
does not exist) — that last fact is why part 4 exists.

```
+-------------------------------+          +-----------------------------+
| Windows 11                    |          | RunPod (x86_64 GPU host)    |
|  browser -> localhost:5173    |          |  serverless worker          |
|  vEthernet (WSL) 172.x.x.1    |          |  pod/handler.py + runner.py |
+---------------+---------------+          +--------------^--------------+
                |  WSL2 NAT / mirrored                    |  endpoint.run()
+---------------v---------------+                         |
| WSL2 Ubuntu                   |  dispatch / poll / download
|  Guaardvark API :5000         |-------------------------+
|  Vite UI :5173                |
|  plugins (ComfyUI, trainer)   |
|  PostgreSQL / Redis / Ollama  |
+-------------------------------+
```

---

## Part 0 — WSL itself

Do these once, from **Windows** PowerShell.

```powershell
wsl --install -d Ubuntu-22.04
wsl --update
wsl -l -v          # want: VERSION 2, STATE Running
```

### systemd must be on (`start.sh` needs it)

Guaardvark starts PostgreSQL, Redis and Ollama as services. Without systemd,
`start_postgres.sh` falls back to `pg_ctlcluster` and Redis/Ollama have no
service to start. Check inside WSL:

```bash
ps -p 1 -o comm=        # want: systemd
```

If it prints anything else, `/etc/wsl.conf` needs:

```ini
[boot]
systemd=true
```

then `wsl --shutdown` from PowerShell and reopen.

### `.wslconfig` — the placement trap

`C:\Users\<you>\.wslconfig` is only read **under `[wsl2]`**. Anything above the
header is silently ignored. This is the file on the reference box:

```ini
guiApplications=true
networkingMode=mirrored     # <-- above [wsl2]: IGNORED

[wsl2]
memory=16GB
swap=4GB
```

It *looks* configured for mirrored networking and is not — `ip route` still
shows the NAT gateway, which is the single most common source of "why can't WSL
reach my Windows ComfyUI". Correct form:

```ini
[wsl2]
memory=16GB
swap=4GB
networkingMode=mirrored
```

Then `wsl --shutdown`. With mirrored networking actually on, `localhost` works
in both directions; with default NAT it works Windows→WSL only (part 2).

### GPU: the Windows driver is the only driver

Never install an NVIDIA driver inside WSL. Passthrough comes from the Windows
driver; WSL exposes it at `/usr/lib/wsl/lib`.

```bash
nvidia-smi            # absent => no GPU passthrough on this box
ls /proc/driver/nvidia # absent => same
```

If `nvidia-smi` is missing: it is not a Guaardvark problem, and no amount of
`pip install torch` fixes it. Either fix the Windows driver, or plan on the
RunPod path in part 4 (which is what the reference box does).

### Keep the checkout on ext4

Clone into `~/…`, **not** `/mnt/c/…`. Over the 9p mount, `npm install`, the Vite
build and Postgres data files are several times slower and lose POSIX
permissions (executable bits, symlinks). Guaardvark's own file browser already
excludes `/mnt` roots when it runs on WSL.

```bash
df -h /            # the WSL virtual disk, e.g. 251G
df -h /mnt/c       # the Windows disk, if you must
```

Model files and Docker images are measured in tens of GB; check free space on
the WSL disk before the first generation.

---

## Part 1 — Install Guaardvark

This fork is not upstream `main` (that mirror has the cloud chat providers
removed). Install `cloud-plus`:

```bash
sudo apt update && sudo apt install -y curl git
git clone -b cloud-plus https://github.com/Kwik-Dev/guaardvark.git ~/guaardvark
cd ~/guaardvark
./start.sh
```

`./start.sh` provisions the whole stack and is safe to re-run:

- Python 3.12 (apt/deadsnakes, or `uv` when sudo is unavailable — 22.04's
  system `python3` is 3.9, which is too old)
- `backend/venv`, Python dependencies, frontend `npm install` + build
- PostgreSQL + the `vector` extension (pgvector), Redis, Ollama
- database creation and migrations, then the API, Celery workers and Vite

Expect one sudo password prompt. Do **not** run it with `sudo` — it asks by
itself (`GUAARDVARK_ALLOW_ROOT=1` only for root-only hosts).

| Service | URL (inside WSL) |
|---|---|
| Web UI | http://localhost:5173 |
| API | http://localhost:5000 |
| Health | http://localhost:5000/api/health |

Ports are `VITE_PORT` (5173) and `FLASK_PORT` (5000); both are read from `.env`.
macOS moves the API to 5055 for AirPlay — Linux/WSL stays on 5000 unless you
set it.

### `.env` — the four lines that matter

```bash
HF_TOKEN=hf_...                 # optional: stops unauthenticated HF rate limits on first model download
FLASK_PORT=5000                 # only if 5000 is taken on this box
VITE_PORT=5173
GUAARDVARK_CORS_ORIGINS=http://gpubox.lan:5173   # see part 2; comma-separated if several
```

Everything else (plugin ports, ComfyUI URL, API key) has a sane default and is
covered in `INSTALL.md`.

Useful switches afterwards:

```bash
./start.sh --test          # health diagnostics
./stop.sh                  # stop services (--keep-ollama, --all)
./start.sh --external-ollama   # you run `ollama serve` yourself
```

---

## Part 2 — Reaching it from the Windows browser

**Default NAT (what the reference box actually runs):** WSL2 forwards Windows
`localhost` into the distro, so `http://localhost:5173` in Edge/Chrome works with
no configuration. The reverse direction (WSL → a service on Windows) needs the
gateway IP, not `localhost`:

```bash
ip route | awk '/^default/{print $3; exit}'   # e.g. 172.17.112.1 = vEthernet (WSL)
```

That address is **not stable across `wsl --shutdown`** — always resolve it, never
hard-code it.

**If you browse by a name** (`http://gpubox.lan:5173`, a Tailscale name, or a
reverse proxy), the backend refuses with `host_not_allowed` (HTTP 421) and the
log names the address to add:

```bash
# .env
GUAARDVARK_CORS_ORIGINS=http://gpubox.lan:5173
```

Restart the backend after editing. The same setting covers `cross_site_request`
refusals behind a proxy, and `VITE_ALLOWED_HOSTS` controls Vite's own check.

**Protected actions** (running tools, automation, backups, file edits) need no
key when the browser is *on the Guaardvark machine*; a Windows browser reaching
WSL counts as another device. Either turn on **Settings → Access → Network
access**, or create an API key there and paste it once per browser.

---

## Part 3 — Docker inside WSL (needed for the LoRA pod image)

Three ways, pick one.

### A. Docker Desktop + WSL integration (reference box)

Docker Desktop must be **running**; the CLI is a symlink into its WSL distro:

```bash
ls -l /usr/bin/docker
# /usr/bin/docker -> /mnt/wsl/docker-desktop/cli-tools/usr/bin/docker

docker version --format '{{.Client.Version}} / {{.Server.Version}}'
docker compose version && docker buildx version
```

If Docker Desktop is closed, `/usr/bin/docker` is a **dangling symlink** and
every docker command fails with "No such file or directory" — that is the
symptom, and starting Docker Desktop is the fix (or part A.1 below).

Start it from WSL **without holding a pipe open**:

```bash
# right
nohup /mnt/c/Windows/System32/cmd.exe /c start "" \
  "C:\Program Files\Docker\Docker\Docker Desktop.exe" >/dev/null 2>&1 &

# wrong — HANGS FOR MINUTES: the launched GUI inherits the pipe's stdout,
# so `head` never sees EOF and the command never returns
cmd.exe /c start "" "...\Docker Desktop.exe" | head -3
```

The engine takes 30–60 s to answer after launch; poll instead of sleeping:

```bash
until docker info >/dev/null 2>&1; do sleep 3; done
```

### B. Native Docker in the distro

```bash
sudo apt install docker.io docker-compose-v2 docker-buildx
sudo usermod -aG docker $USER      # then log out/in (newgrp is not on 26.04)
```

Independent of Windows, but no GPU passthrough without
`nvidia-container-toolkit`, and it competes with Docker Desktop if both are
installed.

### C. No local Docker at all — build in CI

`.github/workflows/pod-image.yml` builds the LoRA-trainer image as
`linux/amd64` and pushes it to GHCR. Trigger `Actions → "Pod image (LoRA
trainer)" → Run workflow`, or push a tag `pod-image-3.3.0`. This is the safest
option for a small WSL disk: the multi-GB pull and build cache stay on GitHub's
runners. Point the endpoint at `ghcr.io/<owner>/guaardvark-lora-trainer:<tag>`.

For the core Guaardvark stack in containers (API/UI/Postgres/Redis/Ollama, no
plugins or ComfyUI):

```bash
./start-docker.sh          # CPU
./start-docker.sh --gpu    # needs nvidia-container-toolkit AND GPU in WSL
```

---

## Part 4 — LoRA training on RunPod

Local training on this class of box is a non-starter (no GPU passthrough), so
the `runpod_lora_trainer` plugin dispatches training to a serverless endpoint
and downloads the `.safetensors` afterwards. It **excludes** the local
`lora_trainer` plugin by manifest, claims no VRAM, and holds no local daemon.

### 4.1 Prerequisites

- RunPod account with credit (new accounts get ~$1; that is minutes, not a run)
- RunPod API key: Console → Settings → API Keys → **Restricted**, scoped to the
  training endpoint → `rpa_...`
- A registry you can push to (Docker Hub or GHCR)
- Optional but recommended: Cloudflare R2 bucket (S3-compatible) for staging
  input images and returning the artifact

### 4.2 Build and push the pod image

Context must be `plugins/` — the image bundles `runpod_lora_trainer/pod/*`
**and** the local trainer scripts, so the pod runs the same training code as a
local run.

```bash
cd ~/guaardvark/plugins
docker build --platform linux/amd64 \
  -f runpod_lora_trainer/pod/Dockerfile \
  -t docker.io/<username>/guaardvark-lora-trainer:3.3.0 .
docker push docker.io/<username>/guaardvark-lora-trainer:3.3.0
```

- Base image: `pytorch/pytorch:2.9.0-cuda12.8-cudnn9-runtime`. Not 2.5.1 — the
  pinned `diffusers 0.42.1` imports `torch.accelerator`, which needs torch ≥ 2.7.
  The endpoint host driver must therefore be ≥ 570.
- `--platform linux/amd64` is mandatory if you ever build on Apple Silicon or
  arm64; harmless-and-recommended on x86_64 WSL.
- The image ships **code, not weights**. It sets
  `GUAARDVARK_LORA_ALLOW_HF_DOWNLOAD=1` and `HF_HOME=/app/hf-cache`; the ~20 GB
  Z-Image base downloads on first load. Mount a network volume at
  `/app/hf-cache` or keep `workersMin ≥ 1`, or you pay that download per cold
  start over and over.
- Pod dependencies are pinned (`diffusers==0.42.1`, `peft==0.21.2`,
  `transformers==5.22.2`, `accelerate==1.15.0`, `runpod~=1.7.6`,
  `boto3`, `safetensors`, `bitsandbytes`) — do not loosen them to bare names.
- Tag with a version, never `latest`: `:latest` on the public repo has been an
  arm64 build before and simply cannot run on RunPod's x86_64 hosts.

### 4.3 Registry auth (private image only)

Register the credentials on RunPod (RunPod MCP
`runpod_create-container-registry-auth`, or the console): registry
`docker.io` / `index.docker.io/v1/`, username, and a Docker Hub **personal
access token** as the password — not the account password.

### 4.4 Create the endpoint

Serverless is two objects: a **template** (`imageName`, `env`,
`containerDiskInGb`, `isServerless: true`) and an **endpoint** (`templateId`, GPU
pools, worker counts, timeouts). Console or REST v2 (`POST /v1/templates`, then
`POST /v1/endpoints`).

- `gpuPoolIds`: `["AMPERE_24"]` (RTX 3090, cheaper) or `["ADA_24"]` (4090)
- `workersMin` / `workersMax`: `0` / `1`
- `executionTimeoutMs` ≥ `GUAARDVARK_RUNPOD_MAX_JOB_SECONDS` (default 10800 s)

What actually bites when provisioning by API (verified 2026-11-11, REST v2):

- `PATCH /v1/endpoints/{id}` accepts `workersMax`, `workersMin`,
  `executionTimeoutMs`, `minCudaVersion`, `templateId` — **not** `imageName`;
  that lives on the template. Unknown keys return
  `400 Extra input keys provided in request body`.
- `env` lives on the **template**, and a changed env only reaches **new**
  workers. Recycle: `PATCH {workersMax: 0}`, wait for `workers` to drain, then
  `PATCH {workersMax: 1}`. A warm worker keeps the old env and you chase a
  phantom bug.
- `workersMax: 0` means **paused**: submits fail with
  `409 ENDPOINT_PAUSED … Set max_workers > 0`. You are billed for warm workers,
  not for existing config — pause when idle.
- Leave `minCudaVersion` at `12.0`. Pinning `12.8` is a hard host filter and can
  leave jobs `IN_QUEUE` forever.
- A template deleted under a live endpoint leaves the endpoint stuck in
  `initializing` with no worker and no error. Recreate the template and repoint
  `templateId`.

### 4.5 `.env`

```bash
# route training to RunPod: auto = plugin state decides, runpod = force
GUAARDVARK_LORA_BACKEND=auto

GUAARDVARK_RUNPOD_ENDPOINT_ID=<endpoint id>
GUAARDVARK_RUNPOD_API_KEY=rpa_...

# Cloudflare R2 (optional; without it staging degrades to a network volume / file://)
GUAARDVARK_RUNPOD_S3_ENDPOINT_URL=https://<accountid>.r2.cloudflarestorage.com
GUAARDVARK_RUNPOD_S3_ACCESS_KEY=<r2 key>
GUAARDVARK_RUNPOD_S3_SECRET_KEY=<r2 secret>
GUAARDVARK_RUNPOD_OUTPUT_BUCKET=guaardvark-loras
GUAARDVARK_RUNPOD_S3_PREFIX=kwiksher        # optional folder prefix

# tuning (defaults shown)
GUAARDVARK_RUNPOD_POLL_INTERVAL=15
GUAARDVARK_RUNPOD_MAX_JOB_SECONDS=10800
```

### 4.6 Enable the plugin

Plugins UI → **RunPod LoRA Trainer**. That disables the local `lora_trainer` and
routes `_train_impl` to the remote trainer. Input images are **not** set in
`.env`: they come from the Cast **Subject** (reference images ∪ approved
generator samples), staged by the client to the S3/R2 bucket or a shared network
volume.

### 4.7 Preflight before you pay

```bash
backend/venv/bin/python plugins/runpod_lora_trainer/preflight.py \
  --dataset ~/workspace/kwik/helloworld/datasets/hero_v1 \
  --dataset ~/workspace/kwik/helloworld/datasets/friend_v1 \
  --image docker.io/<username>/guaardvark-lora-trainer:3.3.0 \
  --smoke --probe-load
```

Exit 0 means ready. The ladder, cheapest first:

| Check | Catches |
|---|---|
| client config | missing endpoint id / API key |
| image platform | an arm64 tag the hosts cannot run |
| dataset | missing captions, trigger absent from a caption, too few images, what square prep does to a 2:3 sheet |
| endpoint health | endpoint paused / not answering |
| `--smoke` | in-service wiring + S3 round-trip, seconds, no training |
| `--probe-load` | **the pod loads the base model** — the "no weights, `local_files_only`" failure that otherwise surfaces only on a real run |

`GUAARDVARK_RUNPOD_DRY_RUN=1` under pytest exercises dispatch → poll → ingest
with a stub artifact, so wiring changes cost nothing.

### 4.8 The result

On completion the client downloads the `.safetensors` to
`data/training/loras/<name>_v<N>.safetensors`, writes the schema-v2 sidecar,
marks the subject trained and offers the LoRA to ComfyUI. Transport depends on
what the pod can reach: presigned `https://` (normal with R2), `s3://` (RunPod
network volume), or `file://` (only when that volume is mounted at the same path
locally).

---

## Part 5 — If ComfyUI stays on Windows

Guaardvark can run in WSL while ComfyUI runs natively on Windows beside the same
GPU. Under default NAT, `127.0.0.1:8188` inside WSL is WSL's own loopback and
**never** reaches Windows:

```bash
COMFY_HOST=$(ip route | awk '/^default/{print $3; exit}')
export GUAARDVARK_COMFYUI_URL="http://${COMFY_HOST}:8188"
```

ComfyUI must listen on `0.0.0.0` (`--listen 0.0.0.0`); its default
`127.0.0.1` is unreachable from WSL. Guaardvark resolves this itself when it can
(`backend/utils/comfyui_url.py`), but an explicit `GUAARDVARK_COMFYUI_URL` wins.
Under real mirrored networking, `localhost:8188` works in both directions and
`--listen 127.0.0.1` is enough.

The full verified write-up for an 8 GB card is
[`WINDOWS_COMFYUI_8GB.md`](windows-comfyui-8gb.md).

---

## Verification checklist

Run in order; each line is a stop-if-it-fails.

```bash
# 1 WSL sane
ps -p 1 -o comm=                                  # systemd
free -g | head -2                                 # memory
df -h /                                           # space for models
nvidia-smi || echo "CPU-only: train on RunPod (part 4)"

# 2 Guaardvark up
cd ~/guaardvark && ./start.sh --test
curl -s localhost:5000/api/health
curl -sI localhost:5173 | head -1

# 3 from the Windows browser
#    http://localhost:5173  -> UI loads, chat answers
#    Settings -> Access    -> network access or API key

# 4 docker
docker version --format 'client {{.Client.Version}} server {{.Server.Version}}'
docker images | grep lora-trainer

# 5 RunPod
backend/venv/bin/python plugins/runpod_lora_trainer/preflight.py --image <tag> --smoke
```

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `docker: No such file or directory` on every call | `/usr/bin/docker` is Docker Desktop's symlink and the app is closed. Start it (part 3A) or install distro Docker. |
| A WSL command that launches a Windows GUI never returns | The GUI inherited the pipeline's stdout. Do not pipe the launch into `head` or `tee`; redirect `>/dev/null 2>&1` and background it. |
| `host_not_allowed` (421) / `cross_site_request` | Browsing by a name the backend does not answer to. Add the exact address from `logs/backend.log` to `GUAARDVARK_CORS_ORIGINS`, restart. |
| Page asks for the API key | Browser counts as another device. Settings → Access: network access, or paste the key once per browser. |
| Chat/progress never arrives, UI otherwise fine | Same origin problem as above — SSE is refused with the page's requests. |
| `extension "vector" is not available` | `sudo apt-get install -y postgresql-<major>-pgvector` then `CREATE EXTENSION IF NOT EXISTS vector;` in the `guaardvark` database. |
| Ollama says a model is missing that `ollama list` shows | Two model stores: a hand-started `ollama serve` reads `~/.ollama/models`, the systemd service reads `/usr/share/ollama/.ollama/models`. Stop the manual one, `sudo systemctl restart ollama`. |
| `start.sh` is "not re-provisioning" PostgreSQL | Your `DATABASE_URL` names a non-stock role/db and the connection failed; it never resets a role it did not create. Fix the password, or `--skip-postgres`. |
| Postgres/Redis will not start | systemd missing (part 0). `ls /run/systemd/system`; if absent, the fallbacks are containers/WSL1 territory. |
| ComfyUI unreachable from WSL | NAT loopback: use the gateway IP, `--listen 0.0.0.0`, or turn on mirrored networking *under `[wsl2]`* and `wsl --shutdown`. |
| RunPod job `IN_QUEUE` forever | `minCudaVersion` pinned too high, or no worker in the chosen GPU pool, or endpoint paused (`workersMax: 0`). |
| `409 ENDPOINT_PAUSED` | `PATCH {workersMax: 1}` before dispatching. |
| Pod started, then "no weights / local_files_only" | Base model not in `HF_HOME`; mount a network volume at `/app/hf-cache` or keep a warm worker. `--probe-load` catches this before a real run. |
| Endpoint stuck `initializing`, no worker | Its template was deleted. Recreate the template, repoint `templateId`. |
| Environment change on the pod has no effect | `env` is on the template and only reaches new workers — recycle the worker pool. |
| Image pull fails on RunPod | Private registry without credentials, or an arm64 tag. Register registry auth, use an explicit amd64 version tag. |
| `start.sh is running as root` | Run as your user. Root-only hosts: `GUAARDVARK_ALLOW_ROOT=1`. |
| Wrong venv after an upgrade | `rm -rf backend/venv && ./start.sh`. |

---

## Related docs

- [`../../INSTALL.md`](../../INSTALL.md) — canonical install, Docker, plugin ports, API key, CORS
- [`RunPod_LoRA_training.md`](../cloud/runpod-lora-training.md) — trainer architecture, config reference, provisioning notes
- [`RunPod_LoRA_training_issues.md`](../cloud/runpod-lora-training-issues.md) — failure log from real runs
- [`WINDOWS_COMFYUI_8GB.md`](windows-comfyui-8gb.md) — WSL ↔ Windows ComfyUI, 8 GB budgets
- [`HARDWARE.md`](../HARDWARE.md) — what each tier of machine can actually run
- [`CLOUD_PLUS.md`](../cloud/cloud-plus.md) — this fork, the installer's traps, cloud opt-in
