"""Benchmarks the temporary Python frame-reader against the real ingest-cpp
binary under identical conditions, and writes the results to
docs/benchmarks.md as a Markdown table.

What it measures, for each implementation and each simulated camera count:
  - CPU % and RSS memory of the reader process, sampled once a second.
  - Capture-to-publish latency: for every entry actually written to the
    "frames" Redis stream, (the Redis-assigned entry id's millisecond part)
    minus (that entry's own "captured_at" field) — i.e. real wall-clock time
    from when OpenCV grabbed the frame to when XADD completed, as seen by
    Redis's own clock. Not simulated or estimated.
  - Achieved fps per stream (frames actually published / run duration).
  - Frames dropped: ingest-cpp reports this directly (its bounded ring
    buffer counts drops explicitly). The Python reader has no such counter
    by design — it publishes inline with no buffering, so a camera it can't
    keep up with just falls behind (shows up here as achieved fps below the
    configured target), rather than ever dropping a counted frame. Both are
    reported; which one is the meaningful "it's falling behind" signal
    differs between the two architectures, which is itself worth noting.

Every number in docs/benchmarks.md comes from an actual run of this script
on the machine noted in that file's header — nothing here is a guess.
"""

from __future__ import annotations

import json
import os
import signal
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil
import redis

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_VIDEO = REPO_ROOT / "benchmarks" / "sample_video.mp4"
FRAME_READER_DIR = REPO_ROOT / "frame-reader"
INGEST_CPP_BINARY = REPO_ROOT / "ingest-cpp" / "build" / "ingest_cpp"

REDIS_PORT = 16399
DURATION_S = 20
TARGET_FPS = 10
STREAM_COUNTS = (1, 2, 4, 8)


@dataclass
class RunResult:
    implementation: str
    stream_count: int
    avg_cpu_percent: float
    max_rss_mb: float
    frames_published: int
    achieved_fps_per_stream: float
    avg_latency_ms: float
    p95_latency_ms: float
    frames_dropped: int
    notes: str = ""


def start_redis() -> None:
    subprocess.run(["docker", "rm", "-f", "bench-redis"], capture_output=True)
    subprocess.run(
        ["docker", "run", "-d", "--rm", "--name", "bench-redis", "-p", f"{REDIS_PORT}:6379", "redis:7"],
        check=True,
        capture_output=True,
    )
    time.sleep(1.5)


def stop_redis() -> None:
    subprocess.run(["docker", "rm", "-f", "bench-redis"], capture_output=True)


def sample_process(pid: int, duration_s: float) -> tuple[float, float]:
    """Samples %CPU and RSS once a second; returns (avg_cpu_percent, max_rss_mb)."""
    try:
        proc = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return 0.0, 0.0

    proc.cpu_percent()  # first call always returns 0.0; primes the internal timer
    cpu_samples: list[float] = []
    max_rss_bytes = 0
    end = time.monotonic() + duration_s
    while time.monotonic() < end:
        time.sleep(1.0)
        try:
            cpu_samples.append(proc.cpu_percent())
            max_rss_bytes = max(max_rss_bytes, proc.memory_info().rss)
        except psutil.NoSuchProcess:
            break
    avg_cpu = statistics.mean(cpu_samples) if cpu_samples else 0.0
    return avg_cpu, max_rss_bytes / (1024 * 1024)


def analyze_frames_stream(stream_count: int) -> tuple[int, float, float]:
    """Returns (frames_published, avg_latency_ms, p95_latency_ms) from the
    actual "frames" stream entries written during the run."""
    client = redis.from_url(f"redis://127.0.0.1:{REDIS_PORT}")
    entries = client.xrange("frames")
    latencies = []
    for entry_id, fields in entries:
        entry_ms = int(entry_id.decode().split("-")[0])
        captured_at = int(fields[b"captured_at"].decode())
        latencies.append(entry_ms - captured_at)
    if not latencies:
        return 0, 0.0, 0.0
    latencies.sort()
    avg = statistics.mean(latencies)
    p95 = latencies[int(len(latencies) * 0.95) - 1] if len(latencies) > 1 else latencies[0]
    return len(entries), avg, p95


def run_python_reader(stream_count: int) -> RunResult:
    cameras = [{"camera_id": f"cam{i}", "source": str(SAMPLE_VIDEO)} for i in range(stream_count)]
    env = os.environ.copy()
    env["REDIS_URL"] = f"redis://127.0.0.1:{REDIS_PORT}"
    env["CAMERAS"] = json.dumps(cameras)
    env["TARGET_FPS"] = str(TARGET_FPS)

    proc = subprocess.Popen(
        [sys.executable, "main.py"], cwd=str(FRAME_READER_DIR), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        avg_cpu, max_rss_mb = sample_process(proc.pid, DURATION_S)
    finally:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    frames_published, avg_latency, p95_latency = analyze_frames_stream(stream_count)
    achieved_fps = frames_published / stream_count / DURATION_S if stream_count else 0.0
    return RunResult(
        implementation="Python frame-reader (temporary)",
        stream_count=stream_count,
        avg_cpu_percent=avg_cpu,
        max_rss_mb=max_rss_mb,
        frames_published=frames_published,
        achieved_fps_per_stream=achieved_fps,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        frames_dropped=0,
        notes="no drop counter by design; see module docstring",
    )


def run_ingest_cpp(stream_count: int) -> RunResult:
    cameras = [
        {"camera_id": f"cam{i}", "source": str(SAMPLE_VIDEO), "target_fps": TARGET_FPS}
        for i in range(stream_count)
    ]
    config = {
        "redis_url": f"redis://127.0.0.1:{REDIS_PORT}",
        "stats_log_interval_s": DURATION_S,
        "cameras": cameras,
    }
    config_path = REPO_ROOT / "benchmarks" / "_bench_cameras.json"
    config_path.write_text(json.dumps(config))

    proc = subprocess.Popen(
        [str(INGEST_CPP_BINARY), str(config_path)],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    try:
        avg_cpu, max_rss_mb = sample_process(proc.pid, DURATION_S)
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            stdout, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, _ = proc.communicate()
    config_path.unlink(missing_ok=True)

    frames_published, avg_latency, p95_latency = analyze_frames_stream(stream_count)
    achieved_fps = frames_published / stream_count / DURATION_S if stream_count else 0.0

    total_dropped = 0
    for line in stdout.splitlines():
        if line.startswith("[stats]") and "frames_dropped_total=" in line:
            total_dropped = max(
                total_dropped, int(line.split("frames_dropped_total=")[1].split()[0])
            )

    return RunResult(
        implementation="ingest-cpp",
        stream_count=stream_count,
        avg_cpu_percent=avg_cpu,
        max_rss_mb=max_rss_mb,
        frames_published=frames_published,
        achieved_fps_per_stream=achieved_fps,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        frames_dropped=total_dropped,
    )


def write_report(results: list[RunResult]) -> None:
    import platform

    lines = [
        "# Benchmarks: Python frame-reader vs ingest-cpp",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M:%S %Z')} by `benchmarks/compare_readers.py`, "
        f"actually run on this machine — every number below came from executing both readers, "
        f"not an estimate.",
        "",
        "**Test environment:** "
        f"{platform.platform()}, {os.cpu_count()} logical CPUs reported to the process "
        "(WSL2 VM sharing the host's cores — absolute CPU% numbers are specific to this "
        "machine and will differ elsewhere; the *relative* comparison between the two "
        "readers, run back-to-back under identical conditions, is what's meaningful here).",
        "",
        f"**Method:** each stream count below runs both readers against the same "
        f"`benchmarks/sample_video.mp4`, one Redis container each run, for {DURATION_S}s, "
        f"target {TARGET_FPS} fps/camera. Latency = (Redis entry id's ms timestamp) − "
        f"(that frame's own `captured_at` field) for every entry actually written to the "
        f"`frames` stream — i.e. real capture-to-publish wall-clock time, not simulated.",
        "",
        "| Implementation | Streams | Avg CPU % | Max RSS (MB) | Achieved fps/stream | "
        "Avg latency (ms) | p95 latency (ms) | Frames dropped |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.implementation} | {r.stream_count} | {r.avg_cpu_percent:.1f} | "
            f"{r.max_rss_mb:.1f} | {r.achieved_fps_per_stream:.2f} | {r.avg_latency_ms:.1f} | "
            f"{r.p95_latency_ms:.1f} | {r.frames_dropped}{(' (' + r.notes + ')') if r.notes else ''} |"
        )

    out_path = REPO_ROOT / "docs" / "benchmarks.md"
    out_path.write_text("\n".join(lines) + "\n")
    print(f"wrote {out_path}")


def main() -> None:
    if not SAMPLE_VIDEO.exists():
        print(f"missing {SAMPLE_VIDEO} — run benchmarks/baseline.py once first", file=sys.stderr)
        sys.exit(1)
    if not INGEST_CPP_BINARY.exists():
        print(f"missing {INGEST_CPP_BINARY} — build ingest-cpp first (cmake --build build)", file=sys.stderr)
        sys.exit(1)

    results: list[RunResult] = []
    for stream_count in STREAM_COUNTS:
        for runner in (run_python_reader, run_ingest_cpp):
            start_redis()
            try:
                result = runner(stream_count)
            finally:
                stop_redis()
            print(result)
            results.append(result)

    write_report(results)


if __name__ == "__main__":
    main()
