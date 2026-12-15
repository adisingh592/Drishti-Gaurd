"""Phase 0 baseline benchmark for the current (pre-rewrite) Drishti Guard pipeline.

Runs the real inference pipeline — the same detector the FastAPI backend uses —
against a sample video for a fixed wall-clock budget, then prints and saves the
measured frames/sec, YOLO inference latency, and capture-to-result latency.

Every number below comes from actually running this script; none are invented.

Usage (from the repo root):
    inference-worker/.venv/Scripts/python benchmarks/baseline.py
    inference-worker/.venv/Scripts/python benchmarks/baseline.py --seconds 60 --video path/to/clip.mp4
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
WORKER_ROOT = REPO_ROOT / "inference-worker"
SAMPLE_VIDEO = BENCH_DIR / "sample_video.mp4"
DOCS_FILE = REPO_ROOT / "docs" / "benchmarks.md"

# The app's Settings() loads "./.env" relative to the process cwd, and its
# modules assume they're importable as "app.*" / "ai_models.*" from this root.
os.chdir(WORKER_ROOT)
sys.path.insert(0, str(WORKER_ROOT))

import cv2  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.services.pipeline import get_detector, get_weapon_detector  # noqa: E402
from app.services.timing import PipelineTimingReport, now as timing_now  # noqa: E402


def ensure_sample_video(path: Path) -> Path:
    """Reuse a committed sample clip, or synthesize a deterministic one.

    A real CCTV clip isn't checked into the repo (licensing/size), so a
    reproducible synthetic clip — a moving rectangle over a static background,
    same resolution/fps as the clips used during manual testing — stands in.
    It exercises the exact same decode -> batch -> detect path; only the
    *content* being detected is synthetic, not the measured latencies.
    """
    if path.exists():
        return path

    import numpy as np

    width, height, fps, duration_s = 640, 360, 30, 20
    frame_count = fps * duration_s
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    rng = np.random.default_rng(seed=42)
    bg = rng.integers(60, 180, (height, width, 3), dtype=np.uint8)
    for i in range(frame_count):
        frame = bg.copy()
        x = int((i / frame_count) * (width - 80))
        y = height // 2 - 40
        cv2.rectangle(frame, (x, y), (x + 80, y + 80), (40, 180, 40), -1)
        writer.write(frame)
    writer.release()
    return path


def run_benchmark(video_path: Path, seconds: float) -> PipelineTimingReport:
    settings = get_settings()
    detector = get_detector()
    weapon_detector = get_weapon_detector() if settings.enable_weapon_scan else None

    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    sample = max(1, settings.frame_sample_rate)
    batch_size = settings.batch_size

    timing = PipelineTimingReport(source_id=f"baseline:{video_path.name}")
    capture_times: dict[int, float] = {}
    frames_batch: list = []
    nums_batch: list[int] = []
    frame_idx = 0
    processed = 0

    def flush_batch() -> None:
        nonlocal processed
        if not frames_batch:
            return
        inference_start = timing_now()
        dets = detector.detect_batch(frames_batch, nums_batch, fps)
        inference_elapsed = timing_now() - inference_start
        per_frame_latency = inference_elapsed / len(nums_batch)
        for _ in nums_batch:
            timing.inference_latency.add(per_frame_latency)

        if weapon_detector and weapon_detector.is_active:
            person_boxes = []
            for fn in nums_batch:
                boxes = [d.bbox for d in dets if d.frame_number == fn and d.class_name == "Person"]
                person_boxes.append(boxes)
            weapon_detector.detect_batch(frames_batch, nums_batch, fps, person_boxes)

        reached_at = timing_now()
        for fn in nums_batch:
            timing.end_to_end_latency.add(reached_at - capture_times.pop(fn, reached_at))
        processed += len(frames_batch)
        frames_batch.clear()
        nums_batch.clear()

    loop_start = timing_now()
    while timing_now() - loop_start < seconds:
        ret, frame = cap.read()
        if not ret:
            # Loop the clip so a short sample video can still fill the time budget.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            frame_idx = 0
            continue
        if frame_idx % sample == 0:
            frames_batch.append(frame)
            nums_batch.append(frame_idx)
            capture_times[frame_idx] = timing_now()
            if len(frames_batch) >= batch_size:
                flush_batch()
        frame_idx += 1
    flush_batch()
    cap.release()

    timing.wall_seconds = timing_now() - loop_start
    timing.frames_processed = processed
    return timing


def print_table(timing: PipelineTimingReport) -> str:
    inf = timing.inference_latency.stats_ms()
    e2e = timing.end_to_end_latency.stats_ms()
    lines = [
        f"source: {timing.source_id}",
        f"frames processed: {timing.frames_processed}  wall time: {timing.wall_seconds:.2f}s",
        "",
        f"{'metric':<28}{'avg':>10}{'p50':>10}{'p95':>10}",
        f"{'frames/sec (throughput)':<28}{timing.fps:>10.2f}",
        f"{'YOLO inference latency (ms)':<28}{inf['avg_ms']:>10.1f}{inf['p50_ms']:>10.1f}{inf['p95_ms']:>10.1f}",
        f"{'capture-to-result latency (ms)':<28}{e2e['avg_ms']:>10.1f}{e2e['p50_ms']:>10.1f}{e2e['p95_ms']:>10.1f}",
    ]
    table = "\n".join(lines)
    print(table)
    return table


def save_to_docs(timing: PipelineTimingReport, table: str) -> None:
    inf = timing.inference_latency.stats_ms()
    e2e = timing.end_to_end_latency.stats_ms()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    section = f"""## Baseline

Measured by `benchmarks/baseline.py` on {ts}, against the pre-rewrite upload-and-analyze
pipeline (`inference-worker/app/services/pipeline.py`). "Per camera" below means
per analyzed video source — there is no live multi-camera ingestion yet; that
distinction starts to matter once `ingest-cpp` lands.

- Source: `{timing.source_id}`
- Frames processed: {timing.frames_processed}
- Wall time: {timing.wall_seconds:.2f}s

| Metric | avg | p50 | p95 |
|---|---|---|---|
| Frames/sec (throughput) | {timing.fps:.2f} | — | — |
| YOLO inference latency (ms) | {inf['avg_ms']:.1f} | {inf['p50_ms']:.1f} | {inf['p95_ms']:.1f} |
| Capture-to-result latency (ms) | {e2e['avg_ms']:.1f} | {e2e['p50_ms']:.1f} | {e2e['p95_ms']:.1f} |

```
{table}
```
"""
    DOCS_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = DOCS_FILE.read_text(encoding="utf-8") if DOCS_FILE.exists() else "# Benchmarks\n\n"
    if "## Baseline" in existing:
        before, _, _ = existing.partition("## Baseline")
        existing = before
    DOCS_FILE.write_text(existing.rstrip() + "\n\n" + section, encoding="utf-8")
    print(f"\nSaved to {DOCS_FILE.relative_to(REPO_ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=60.0, help="Wall-clock benchmark duration")
    parser.add_argument("--video", type=Path, default=SAMPLE_VIDEO, help="Video file to analyze")
    args = parser.parse_args()

    video_path = ensure_sample_video(args.video)
    timing = run_benchmark(video_path, args.seconds)
    table = print_table(timing)
    save_to_docs(timing, table)


if __name__ == "__main__":
    main()
