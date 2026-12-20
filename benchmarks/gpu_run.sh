#!/usr/bin/env bash
# Measures end-to-end pipeline latency with GPU inference-worker replicas,
# optionally spread across multiple machines, and saves the full raw output
# so a future run never ends up unreproducible the way the first GPU run did
# (see docs/benchmarks.md, "Multi-machine GPU run" — that run's numbers were
# observed but not logged).
#
# This script is the DRIVER: it runs on whichever machine hosts ingest-cpp
# (and can reach Redis/events-service). It does not start inference-worker
# replicas itself — those run on each GPU machine separately, pointed at this
# machine's Redis/MinIO. See "How to reproduce the GPU run" in
# docs/benchmarks.md for the exact steps on each machine.
#
# Usage:
#   REDIS_URL="redis://<this-machine-ip>:6379" \
#   CAMERA_COUNT=16 WORKER_COUNT=4 DURATION_S=20 \
#   ./benchmarks/gpu_run.sh
#
# WORKER_COUNT is recorded in the output as a label (how many replicas you
# started across your GPU machines) — this script doesn't start them for you,
# since they run as separate `docker compose up --scale inference-worker=N`
# invocations on each remote machine.

set -euo pipefail

CAMERA_COUNT=${CAMERA_COUNT:-16}
WORKER_COUNT=${WORKER_COUNT:-1}
DURATION_S=${DURATION_S:-20}
TARGET_FPS=${TARGET_FPS:-10}
WS_URL=${WS_URL:-ws://localhost:8081/ws}

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INGEST_BIN="$REPO_ROOT/ingest-cpp/build/ingest_cpp"
SAMPLE_VIDEO="$REPO_ROOT/benchmarks/sample_video.mp4"
TIMESTAMP="$(date -u +"%Y%m%dT%H%M%SZ")"
OUT_DIR="$REPO_ROOT/benchmarks/results/gpu_run_$TIMESTAMP"

if [[ ! -x "$INGEST_BIN" ]]; then
  echo "error: $INGEST_BIN not found — build it first (see ingest-cpp/README.md)" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

# Machine info for the driver machine. Each GPU machine's own info (nvidia-smi
# etc.) should be captured separately on that machine and copied alongside
# this run's output — this script only knows about the machine it runs on.
{
  echo "# Driver machine info — $(date -u +"%Y-%m-%d %H:%M:%S UTC")"
  echo "hostname: $(hostname)"
  echo "cpu:"
  (lscpu 2>/dev/null | grep -E "Model name|^CPU\(s\)" | sed 's/^/  /') || echo "  (lscpu unavailable)"
  echo "ram:"
  (free -h 2>/dev/null | sed 's/^/  /') || echo "  (free unavailable)"
  echo "gpu:"
  (nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader 2>/dev/null | sed 's/^/  /') || echo "  (nvidia-smi unavailable on this machine — expected if this is the driver, not a GPU worker machine)"
  echo
  echo "worker_count (as told to this script, not auto-detected): $WORKER_COUNT"
  echo "camera_count: $CAMERA_COUNT"
  echo "duration_s: $DURATION_S"
  echo "target_fps: $TARGET_FPS"
} > "$OUT_DIR/machine_info.txt"

cat "$OUT_DIR/machine_info.txt"
echo

write_config() {
  local n="$1" out="$2"
  python3 - "$n" "$SAMPLE_VIDEO" "$TARGET_FPS" "$out" <<'PY'
import json, sys
n, video, fps, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
cameras = [{"camera_id": f"gpu-cam-{i}", "source": video, "target_fps": fps} for i in range(int(n))]
config = {"redis_url": "redis://localhost:6379", "cameras": cameras}
with open(out, "w") as f:
    json.dump(config, f)
PY
}

config_file="$OUT_DIR/cameras.json"
summary_file="$OUT_DIR/k6_summary.json"
ingest_log="$OUT_DIR/ingest.log"
write_config "$CAMERA_COUNT" "$config_file"

echo "=== running $CAMERA_COUNT simulated camera(s) against $WORKER_COUNT worker(s) for ${DURATION_S}s ===" >&2

docker run --rm -i --network host \
  -e WS_URL="$WS_URL" -e DURATION_S="$DURATION_S" \
  -v "$REPO_ROOT/loadtest:/scripts" \
  grafana/k6 run --summary-export=/scripts/_gpu_summary.json /scripts/pipeline.js \
  > "$OUT_DIR/k6_stdout.log" 2>&1 &
k6_pid=$!
sleep 2

timeout "$((DURATION_S + 5))" "$INGEST_BIN" "$config_file" > "$ingest_log" 2>&1 || true

wait "$k6_pid" || true
cp "$REPO_ROOT/loadtest/_gpu_summary.json" "$summary_file" 2>/dev/null || true
rm -f "$REPO_ROOT/loadtest/_gpu_summary.json"

# Same derivation as loadtest/run_pipeline_sweep.sh: sum the last N stats-log
# lines (one per camera, from the final tick) for total published fps and
# total dropped frames across every simulated camera.
total_fps=$(grep -oE 'fps_published=[0-9.]+' "$ingest_log" | tail -n "$CAMERA_COUNT" | grep -oE '[0-9.]+' | awk '{s+=$1} END {printf "%.2f", s+0}')
dropped=$(grep -oE 'frames_dropped_total=[0-9]+' "$ingest_log" | tail -n "$CAMERA_COUNT" | grep -oE '[0-9]+' | awk '{s+=$1} END {print s+0}')
p50=$(python3 -c "import json;d=json.load(open('$summary_file'));print(round(d['metrics']['alert_latency_ms'].get('med',0),1))" 2>/dev/null || echo "n/a")
p95=$(python3 -c "import json;d=json.load(open('$summary_file'));print(round(d['metrics']['alert_latency_ms'].get('p(95)',0),1))" 2>/dev/null || echo "n/a")
received=$(python3 -c "import json;d=json.load(open('$summary_file'));print(int(d['metrics']['alerts_received']['count']))" 2>/dev/null || echo "0")

{
  echo
  echo "# Result"
  echo "camera_count: $CAMERA_COUNT"
  echo "worker_count: $WORKER_COUNT"
  echo "total_fps_published: $total_fps"
  echo "frames_dropped: $dropped"
  echo "p50_latency_ms: $p50"
  echo "p95_latency_ms: $p95"
  echo "alerts_received: $received"
} | tee -a "$OUT_DIR/machine_info.txt"

echo
echo "Full raw output saved to $OUT_DIR" >&2
echo "Commit this directory if you want the raw logs kept, unlike the first GPU run." >&2
