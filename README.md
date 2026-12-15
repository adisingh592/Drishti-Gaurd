<div align="center">

<img src="dashboard/public/favicon.svg" width="84" alt="DrishtiGuard logo" />

# DrishtiGuard

**Smart Vision. Safer India.**

AI-powered surveillance that spots weapons, crowd risks and safety hazards in CCTV footage, and presents them in a calm, readable command dashboard.

![React](https://img.shields.io/badge/React-19-4b5d23?style=flat-square&logo=react&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-6-4b5d23?style=flat-square&logo=vite&logoColor=white)
![Tailwind](https://img.shields.io/badge/Tailwind-v4-4b5d23?style=flat-square&logo=tailwindcss&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-6b8132?style=flat-square&logo=fastapi&logoColor=white)
![YOLO11](https://img.shields.io/badge/Ultralytics-YOLO11-6b8132?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.10+-6b8132?style=flat-square&logo=python&logoColor=white)

[![events-service](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/events-service.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/events-service.yml)
[![inference-worker](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/inference-worker.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/inference-worker.yml)
[![ingest-cpp](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/ingest-cpp.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/ingest-cpp.yml)
[![dashboard](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/dashboard.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/dashboard.yml)

<img src="docs/screenshots/dashboard-light.png" alt="DrishtiGuard dashboard in light mode" width="920" />

</div>

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Repository layout](#repository-layout)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [AI models](#ai-models)
- [Training pipeline (ML)](#training-pipeline-ml)
- [UI and theme](#ui-and-theme)
- [Troubleshooting](#troubleshooting)

---

## What it does

| Capability | Details |
|---|---|
| **Weapon detection** | Handgun, rifle and knife detection using a Phase 1 YOLO11m model plus a YOLO-World open-vocabulary weapon scan |
| **Crowd intelligence** | Person counting, density estimation, *Crowd / Dense Crowd / Overcrowding* levels |
| **Traffic monitoring** | Car, bus, truck and motorcycle tracking with ByteTrack, plus rash-driving heuristics |
| **Safety monitoring** | Fire, smoke and face-mask (mask / no-mask) detection |
| **Threat scoring** | Merged detections scored as **Safe → Moderate → High → Critical** risk |
| **Reports** | Timeline of events, screenshots of key frames, summary and risk score per video |
| **Dashboard** | Live feed view, active alerts, system status, analytics, crowd/traffic/map pages, and light and dark themes |

Typical flow: **upload a CCTV clip → the backend analyses it → you review events, screenshots and risk in the UI.**

---

## Architecture

```
┌──────────────────────────┐        /api (Vite proxy)        ┌────────────────────────────────────┐
│  dashboard/  (React 19)  │ ──────────────────────────────▶ │  inference-worker/  (FastAPI :8000) │
│  Dashboard · Upload ·    │ ◀────────────────────────────── │  upload · analyze · files           │
│  Alerts · Analytics …    │        JSON + media URLs        │  pipeline · risk scoring            │
└──────────────────────────┘                                 └──────────────┬───────────────────────┘
                                                                            │ USE_MASTER_ENGINE=true
                                                                            ▼
                                                          ┌──────────────────────────────────┐
                                                          │ ai_models/MasterDetectionEngine  │
                                                          │  Model A  Security (frozen)      │
                                                          │  Model B  Crowd                  │
                                                          │  Model C  Traffic                │
                                                          │  Model D  Safety                 │
                                                          └──────────────┬───────────────────┘
                                                                         │ weights
                                                                         ▼
                                                          ┌──────────────────────────────────┐
                                                          │ ml/  Phase 1 training pipeline   │
                                                          │ download → prepare → train →     │
                                                          │ validate → export                │
                                                          └──────────────────────────────────┘
```

`ai_models/` and `ml/` live inside `inference-worker/` — they're implementation detail of the
Python worker, not separate services. This is the pre-rewrite baseline topology; the target
real-time architecture (C++ ingest → Redis Streams → inference workers → Java events service →
Postgres/S3 → dashboard) is being built incrementally alongside it. See
[docs/benchmarks.md](docs/benchmarks.md) for measured baseline throughput and latency.

### Streaming pipeline (Phase 1, in progress)

```
frame-reader (temporary, → ingest-cpp later)
  → Redis Stream "frames"  (XADD, MAXLEN ~ bounded)
    → inference-worker × N  (consumer group "yolo-workers": XREADGROUP → detect → XADD → XACK)
      → Redis Stream "detections"
      → MinIO/S3 (one JPEG snapshot per detection)
```

`upload-api` (the Phase 0 FastAPI service) and `inference-worker` (the new scalable stream
consumer) are now two separate compose services built from the same `inference-worker/`
directory — they share the detector but run different entrypoints (`run.py` vs `python -m
stream.main`). Scale the consumer with `docker compose up --scale inference-worker=3`. The
full wire format and the at-least-once/XAUTOCLAIM recovery contract are in
[docs/stream_contract.md](docs/stream_contract.md).

Analysis pipeline inside the backend:

```
Upload → Master Engine → Model A (+ YOLO-World weapons) → Model D filter
       → Model B crowd heuristics → Model C traffic → Merge → Threat score → Report
```

For the full design, see [docs/MULTI_MODEL_ARCHITECTURE.md](docs/MULTI_MODEL_ARCHITECTURE.md).

---

## Repository layout

```
Drishti-gaurd/
├── dashboard/                  # React 19 + Vite 6 + Tailwind v4 web app  → dashboard/README.md
│   ├── public/                # favicon, static assets
│   └── src/
│       ├── app/
│       │   ├── layouts/       # RootLayout: sidebar + top bar shell
│       │   ├── pages/         # one component per route (+ auth/)
│       │   ├── components/    # brand/ · landing/ · navigation/ · theme/
│       │   └── hooks/         # useBackendHealth (polls /api/health)
│       ├── services/          # typed API client
│       ├── types/ · utils/    # API types and result → UI mapping
│       └── styles/            # theme tokens + global utilities
├── inference-worker/           # FastAPI analysis API + stream consumer    → inference-worker/README.md
│   ├── app/
│   │   ├── api/routes/        # upload · analyze · files   (upload-api service)
│   │   ├── services/          # pipeline, detectors, crowd, traffic, risk scoring, timing
│   │   ├── models/            # Pydantic schemas
│   │   └── config.py          # settings from .env
│   ├── stream/                 # Redis Streams consumer    (inference-worker service)
│   │   ├── config.py · messages.py · storage.py (MinIO/S3) · consumer.py · main.py
│   ├── ai_models/              # multi-model layer                       → ai_models/README.md
│   │   ├── MasterDetectionEngine/ # loads models, merges detections, scores threats
│   │   ├── Model_A_SecurityThreats/   (frozen Phase 1 weights)
│   │   ├── Model_B_CrowdBehavior/ · Model_C_TrafficMonitoring/ · Model_D_SafetyMonitoring/
│   │   ├── common/             # dataset registry + downloaders
│   │   └── scripts/            # dataset audit, B/C/D training pipeline
│   ├── ml/                     # Phase 1 dataset + training pipeline     → ml/README.md
│   │   └── config/ · scripts/ · drishti_ml/ · inference/ · api/ · dashboard/ · docker/
│   ├── scripts/                 # verify_no_frame_loss.py — manual resilience drill
│   ├── tests/                  # pytest
│   └── run.py
├── frame-reader/                # temporary Python frame producer, → ingest-cpp/ later
├── benchmarks/                 # benchmarks/baseline.py — timing harness, see docs/benchmarks.md
├── docs/                        # architecture notes, screenshots, benchmarks.md, stream_contract.md
├── uploads/ · reports/          # runtime output folders (contents git-ignored)
├── docker-compose.yml           # redis, minio, frame-reader, inference-worker, upload-api, dashboard
├── .editorconfig                # shared editor formatting rules
├── .gitattributes                # line-ending + binary rules
└── .gitignore
```

Each top-level component has its own README with setup details. Generated content is never committed: dependencies, datasets, model weights, training runs, uploads and `.env` files.

---

## Getting started

**Prerequisites:** Python 3.10+, Node.js 18+ (with `pnpm` or `npm`), and optionally an NVIDIA GPU with CUDA.

Run the inference worker and the dashboard in two terminals, then open the app:

| URL | What |
|---|---|
| http://localhost:5173 | Landing page |
| http://localhost:5173/app | Dashboard |
| http://localhost:5173/app/upload | Upload & Analyze |
| http://127.0.0.1:8000/docs | Interactive API docs (Swagger) |

### Option A — Docker Compose (one command)

```bash
docker compose up --build
# or, to run 3 scalable stream-consumer replicas:
docker compose up --build --scale inference-worker=3
```

Starts `redis`, `minio`, `frame-reader`, `inference-worker` (the Redis Streams consumer),
`upload-api` (the Phase 0 FastAPI app, port 8000) and `dashboard` (port 5173) together, on the
same network. Model weights and data are bind-mounted from `inference-worker/` on the host, so
anything already set up locally (Phase 1 weights, `.env`) is reused as-is. `frame-reader` needs
`benchmarks/sample_video.mp4` to exist — run `python benchmarks/baseline.py` once first if it
doesn't, or point `CAMERAS` in `docker-compose.yml` at a real source.

### Option B — Run natively

#### 1. Inference worker (FastAPI backend)

```bash
cd inference-worker
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
python run.py
```

#### 2. AI models (once)

Copy the trained Phase 1 weights into Model A. This never overwrites existing weights.

```bash
python -m ai_models.setup_models
```

#### 3. Dashboard

```bash
cd dashboard
pnpm install      # or: npm install
pnpm dev          # or: npm run dev
```

In development, Vite proxies `/api/*` to `http://127.0.0.1:8000` (see `dashboard/vite.config.ts`).
Under Docker Compose this target is overridden to the `inference-worker` service name via the
`VITE_API_PROXY_TARGET` env var, since `127.0.0.1` inside the dashboard container means the
dashboard container itself, not its sibling.

| Script | Purpose |
|---|---|
| `pnpm dev` | Dev server with hot reload |
| `pnpm build` | Production build to `dist/` |
| `pnpm preview` | Serve the production build locally |
| `pnpm typecheck` | TypeScript check |

---

## Configuration

### `inference-worker/.env`

| Variable | Default | Description |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `8000` | API bind address |
| `CORS_ORIGINS` | `http://localhost:5173,…` | Allowed frontend origins |
| `DATA_DIR` | `./data` | Uploads, screenshots, JSON store |
| `MAX_UPLOAD_MB` | `10240` | Upload size limit |
| `MONGODB_URL` | *(empty)* | Leave empty to use `data/db_store.json` |
| `YOLO_MODEL` | `yolo11n.pt` | Base detector |
| `CUSTOM_MODEL_PATH` | `../ml/models/phase1/best.pt` | Trained Phase 1 weights |
| `WEAPON_WORLD_MODEL` | `yolov8s-worldv2.pt` | YOLO-World weapon scanner |
| `ENABLE_WEAPON_SCAN` | `true` | Keep on for handgun/rifle accuracy |
| `WEAPON_CONFIDENCE_THRESHOLD` | `0.22` | Weapon scan threshold |
| `CONFIDENCE_THRESHOLD` | `0.45` | General detection threshold |
| `DEVICE` / `USE_GPU` | `cuda` / `true` | Set `cpu` / `false` without a GPU |
| `USE_MASTER_ENGINE` | `true` | Route analysis through `ai_models/` |
| `FRAME_SAMPLE_RATE` | `5` | Analyse every N-th frame |
| `BATCH_SIZE` | `16` | Inference batch size |
| `SIMULATION_MODE` | `false` | Skip loading YOLO weights (for testing the API/UI without models) |

### `dashboard/.env`

| Variable | Default | Description |
|---|---|---|
| `VITE_API_BASE_URL` | *(empty)* | Leave empty with the Vite proxy; set to the API origin for a separate deployment |

---

## API reference

Base URL: `http://127.0.0.1:8000`

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service health (used by the dashboard's connection indicator) |
| `POST` | `/api/upload` | Upload a video (`multipart/form-data`, field `file`) and get `upload_id` back |
| `POST` | `/api/analyze/{upload_id}` | Start background analysis |
| `GET` | `/api/analyze/{upload_id}/progress` | Poll progress (`status`, `progress`, `current_step`, `message`) |
| `GET` | `/api/analyze/{upload_id}/results` | Full analysis result JSON |
| `GET` | `/api/analytics/{upload_id}` | Alias of results |
| `GET` | `/api/files/videos/{upload_id}` | Stream the uploaded video |
| `GET` | `/api/files/screenshots/{upload_id}/{filename}` | Event screenshot |

```bash
# Example
curl -F "file=@cctv.mp4" http://127.0.0.1:8000/api/upload
curl -X POST http://127.0.0.1:8000/api/analyze/<upload_id>
curl http://127.0.0.1:8000/api/analyze/<upload_id>/progress
```

---

## AI models

| Model | Purpose | Status | Classes / output |
|---|---|---|---|
| **A: Security Threats** | Weapons, people, vehicles | ✅ Trained (Phase 1, **frozen**) | Person, Handgun, Knife, Vehicle, Bus, Truck, Motorcycle |
| **B: Crowd Behaviour** | Density and crowd levels | ⏳ Heuristic fallback | Crowd, Dense_Crowd, Overcrowding |
| **C: Traffic Monitoring** | Vehicle flow and rash driving | ⏳ Uses Model A vehicles + tracker | Vehicle tracks, speed events |
| **D: Safety Monitoring** | Fire, smoke, masks | ⏳ Phase 1 class filter | Fire, Smoke, Mask, No_Mask |

- Model A weights live at `ai_models/Model_A_SecurityThreats/weights/best.pt`. **Do not retrain or overwrite them.**
- To train Models B, C and D once their datasets are ready, run `python ai_models/scripts/audit_datasets.py` and then `python ai_models/scripts/run_bcd_pipeline.py --model all` from the `ml/` virtual environment.
- Threat priority: Handgun, Rifle, Fire, Accident and Violence are **critical**. Knife, Fighting and Overcrowding are **high**. Smoke and mask violations are **medium**.

See [ai_models/README.md](ai_models/README.md) for more detail.

---

## Training pipeline (ML)

The Phase 1 pipeline is sized for an **RTX 3050 6 GB, 32 GB RAM, and a 10 GB dataset cap**.

```powershell
cd inference-worker/ml
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt

python scripts/download_all.py   # SOHAS, Open Images weapons, COCO, RMFD, D-Fire, CrowdHuman, BDD100K, RWF-2000
python scripts/prepare_all.py    # unify to YOLO format → prepared/drishti_phase1
python scripts/train.py          # YOLO11m, 100 epochs, imgsz 640, AMP
python scripts/validate.py       # mAP50 / mAP50-95 / P / R → reports/phase1/metrics.json
python scripts/export.py         # ONNX + TorchScript
```

Full details are in [ml/README.md](ml/README.md).

---

## UI and theme

The interface uses an **"Olive Field"** theme: warm cream surfaces, deep olive accents and soft sage highlights. It aims to feel calm and trustworthy rather than alarming. Red, orange and green are reserved for threat severity, so an alert stands out.

<table>
  <tr>
    <td><img src="docs/screenshots/dashboard-light.png" alt="Dashboard, light mode" /></td>
    <td><img src="docs/screenshots/dashboard-dark.png" alt="Dashboard, dark mode" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Light</sub></td>
    <td align="center"><sub>Dark</sub></td>
  </tr>
</table>

### Palette

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--background` | `#f6f4ec` | `#14160f` | Page |
| `--card` | `#fcfbf6` | `#1c1f16` | Cards, sidebar |
| `--primary` | `#4b5d23` | `#8fa34a` | Primary buttons, badges |
| `--accent` | `#6b8132` | `#a9bd62` | Charts, highlights |
| `--secondary` | `#ebecd6` | `#2a3019` | Active nav, soft fills |
| `--safe` | `#4f7a26` | `#9cc26a` | Safe / low |
| `--warn` | `#d9772b` | `#f0a15a` | Medium / attention |
| `--danger` | `#c93a3a` | `#f07c7c` | High / critical |

All tokens are defined in [`dashboard/src/styles/theme.css`](dashboard/src/styles/theme.css). The Tailwind `cyan`, `blue`, `sky` and `indigo` palettes are **remapped to an olive scale**, and `slate` and `gray` are remapped to warm neutrals, so every page shares the theme. You can also use `bg-olive-500`, `text-safe`, `bg-danger-bg` and similar classes directly.

### Dashboard layout

- **Sidebar**: brand mark, grouped navigation (Monitor / Intelligence / System) and a mission card. On mobile it becomes a slide-in drawer.
- **Top bar**: greeting, a **live backend connection card** that polls `/api/health` every 15 s, a theme toggle and a profile button.
- **Live Detection Feed**: camera frame with detection boxes, FPS and a rolling confidence sparkline.
- **Stats row**: total scans, threats detected, safe count and uptime.
- **Quick Actions**: start a scan, view reports, **export a JSON snapshot** and run a **system check**.
- **Active Alerts / System Status**: severity-coloured alerts and component health. The status button turns amber when the backend is unreachable.

> The dashboard feed, alerts and counters are **sample data** until live camera streams are connected. Backend connectivity and the system check are real.

### Keyboard shortcuts

| Key | Action |
|---|---|
| `Tab` | Open the radial module wheel (quick page switcher) |
| `S` | Toggle the module deck at the bottom |
| Theme button | Switch between light and dark (saved in `localStorage`) |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Top bar shows **Backend Offline** | Start the API (`python inference-worker/run.py`) and check that http://127.0.0.1:8000/api/health returns `{"status":"ok"}` |
| CORS errors in the browser | Add your frontend origin to `CORS_ORIGINS` in `inference-worker/.env` |
| `CUDA out of memory` | Lower `BATCH_SIZE`, or set `DEVICE=cpu` / `USE_GPU=false` |
| No weapons detected | Keep `ENABLE_WEAPON_SCAN=true` and check that `WEAPON_WORLD_MODEL` downloaded |
| Model A weights missing | Run `python -m ai_models.setup_models` after Phase 1 training |
| Testing the API/UI without model weights | Set `SIMULATION_MODE=true` in `inference-worker/.env` |

---

<div align="center">
<sub>DrishtiGuard · Safer journeys. Stronger security.</sub>
</div>
