#!/usr/bin/env bash
# Sweeps simulated camera counts against the live pipeline to find where
# end-to-end alert latency or frame drops start to degrade.
#
# Requires: the full stack already running (`docker compose up -d` from the
# repo root), the native ingest-cpp binary built (ingest-cpp/build/ingest_cpp),
# and Docker available to run the grafana/k6 image.
#
# For each camera count N, this:
#   1. Writes an N-camera config, all pointing at the same sample video, so
#      ingest-cpp replays it N times over as N distinct simulated cameras.
#   2. Runs the real ingest_cpp binary against the stack's Redis for
#      DURATION_S seconds, which drives real frames through inference-worker
#      and events-service exactly as production traffic would.
#   3. Runs loadtest/pipeline.js at the same time, measuring how long each
#      resulting alert took to arrive over the WebSocket.
#   4. Reads ingest-cpp's own periodic stats log for frames dropped.
#
# Usage: STREAM_COUNTS="1 2 4 8" DURATION_S=20 ./run_pipeline_sweep.sh

set -euo pipefail

STREAM_COUNTS=(${STREAM_COUNTS:-1 2 4 8 16})
DURATION_S=${DURATION_S:-20}
TARGET_FPS=${TARGET_FPS:-10}

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INGEST_BIN="$REPO_ROOT/ingest-cpp/build/ingest_cpp"
SAMPLE_VIDEO="$REPO_ROOT/benchmarks/sample_video.mp4"
RESULTS_DIR="$(mktemp -d)"
OUT_MD="$REPO_ROOT/docs/benchmarks.md"

if [[ ! -x "$INGEST_BIN" ]]; then
  echo "error: $INGEST_BIN not found — build it first (see ingest-cpp/README or docs/benchmarks.md)" >&2
  exit 1
fi

write_config() {
  local n="$1" out="$2"
  python3 - "$n" "$SAMPLE_VIDEO" "$TARGET_FPS" "$out" <<'PY'
import json, sys
n, video, fps, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
cameras = [{"camera_id": f"load-cam-{i}", "source": video, "target_fps": fps} for i in range(int(n))]
config = {"redis_url": "redis://localhost:6379", "cameras": cameras}
with open(out, "w") as f:
    json.dump(config, f)
PY
}

echo "| Simulated cameras | p50 latency (ms) | p95 latency (ms) | p99 latency (ms) | Alerts received | Frames dropped |" > "$RESULTS_DIR/rows.md"
echo "|---|---|---|---|---|---|" >> "$RESULTS_DIR/rows.md"

for N in "${STREAM_COUNTS[@]}"; do
  echo "=== $N simulated camera(s) ===" >&2
  config_file="$RESULTS_DIR/cameras_$N.json"
  summary_file="$RESULTS_DIR/k6_summary_$N.json"
  ingest_log="$RESULTS_DIR/ingest_$N.log"
  write_config "$N" "$config_file"

  # Start the WebSocket latency listener first so it's subscribed before
  # ingest-cpp starts publishing.
  docker run --rm -i --network host \
    -e WS_URL="ws://localhost:8081/ws" -e DURATION_S="$DURATION_S" \
    -v "$REPO_ROOT/loadtest:/scripts" \
    grafana/k6 run --summary-export=/scripts/_summary.json /scripts/pipeline.js \
    > "$RESULTS_DIR/k6_stdout_$N.log" 2>&1 &
  k6_pid=$!
  # k6's --summary-export path is inside the container; copy it out via the
  # bind-mounted loadtest dir once the container exits (it writes to the
  # mounted path directly, so this is just where it lands on the host).
  sleep 2

  timeout "$((DURATION_S + 5))" "$INGEST_BIN" "$config_file" > "$ingest_log" 2>&1 || true

  wait "$k6_pid" || true
  cp "$REPO_ROOT/loadtest/_summary.json" "$summary_file" 2>/dev/null || true
  rm -f "$REPO_ROOT/loadtest/_summary.json"

  # Each stats tick logs one line per camera; summing the last N lines (the
  # final tick, across all N simulated cameras) gives the total drop count.
  dropped=$(grep -oE 'frames_dropped_total=[0-9]+' "$ingest_log" | tail -n "$N" | grep -oE '[0-9]+' | awk '{s+=$1} END {print s+0}')
  p50=$(python3 -c "import json;d=json.load(open('$summary_file'));print(round(d['metrics']['alert_latency_ms']['values'].get('med',0),1))" 2>/dev/null || echo "n/a")
  p95=$(python3 -c "import json;d=json.load(open('$summary_file'));print(round(d['metrics']['alert_latency_ms']['values'].get('p(95)',0),1))" 2>/dev/null || echo "n/a")
  p99=$(python3 -c "import json;d=json.load(open('$summary_file'));print(round(d['metrics']['alert_latency_ms']['values'].get('p(99)',0),1))" 2>/dev/null || echo "n/a")
  received=$(python3 -c "import json;d=json.load(open('$summary_file'));print(int(d['metrics']['alerts_received']['values']['count']))" 2>/dev/null || echo "0")

  echo "| $N | $p50 | $p95 | $p99 | $received | $dropped |" >> "$RESULTS_DIR/rows.md"
done

echo "" >> "$OUT_MD"
echo "## Phase 4: pipeline load test (ingest-cpp -> inference-worker -> events-service -> WebSocket)" >> "$OUT_MD"
echo "" >> "$OUT_MD"
echo "Generated $(date -u +"%Y-%m-%d %H:%M:%S UTC") by \`loadtest/run_pipeline_sweep.sh\`, each row running the real pipeline for ${DURATION_S}s at ${TARGET_FPS} fps/camera." >> "$OUT_MD"
echo "" >> "$OUT_MD"
cat "$RESULTS_DIR/rows.md" >> "$OUT_MD"

echo "Results appended to $OUT_MD" >&2
