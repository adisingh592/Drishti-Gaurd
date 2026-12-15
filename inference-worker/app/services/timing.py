"""Lightweight latency sampling used to instrument the analysis pipeline.

No numbers here are invented: every value comes from samples recorded with
time.perf_counter() while the pipeline actually runs.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger("drishti.timing")
logger.setLevel(logging.INFO)
if not logger.handlers:
    # Set up independently of uvicorn's logging config so these lines are
    # never silently dropped by the root logger's default WARNING level.
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(message)s"))
    logger.addHandler(_handler)
    logger.propagate = False


def now() -> float:
    return time.perf_counter()


@dataclass
class LatencySampler:
    """Collects latency samples (seconds) and reduces them to avg/p50/p95."""

    samples: list[float] = field(default_factory=list)

    def add(self, seconds: float) -> None:
        self.samples.append(seconds)

    def stats_ms(self) -> dict[str, float]:
        if not self.samples:
            return {"count": 0, "avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0}
        ordered = sorted(self.samples)
        n = len(ordered)

        def percentile(p: float) -> float:
            idx = min(n - 1, int(round(p * (n - 1))))
            return ordered[idx] * 1000.0

        return {
            "count": n,
            "avg_ms": sum(ordered) / n * 1000.0,
            "p50_ms": percentile(0.50),
            "p95_ms": percentile(0.95),
        }


@dataclass
class PipelineTimingReport:
    """One run's full set of baseline timing numbers for a single video source."""

    source_id: str
    frames_processed: int = 0
    wall_seconds: float = 0.0
    inference_latency: LatencySampler = field(default_factory=LatencySampler)
    end_to_end_latency: LatencySampler = field(default_factory=LatencySampler)

    @property
    def fps(self) -> float:
        return self.frames_processed / self.wall_seconds if self.wall_seconds > 0 else 0.0

    def log_summary(self) -> None:
        inf = self.inference_latency.stats_ms()
        e2e = self.end_to_end_latency.stats_ms()
        logger.info(
            "pipeline_timing source=%s frames=%d wall_s=%.2f fps=%.2f "
            "inference_ms(avg/p50/p95)=%.1f/%.1f/%.1f "
            "end_to_end_ms(avg/p50/p95)=%.1f/%.1f/%.1f",
            self.source_id,
            self.frames_processed,
            self.wall_seconds,
            self.fps,
            inf["avg_ms"], inf["p50_ms"], inf["p95_ms"],
            e2e["avg_ms"], e2e["p50_ms"], e2e["p95_ms"],
        )
