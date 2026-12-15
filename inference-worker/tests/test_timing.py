from app.services.timing import LatencySampler, PipelineTimingReport


def test_latency_sampler_empty():
    sampler = LatencySampler()
    stats = sampler.stats_ms()
    assert stats == {"count": 0, "avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0}


def test_latency_sampler_computes_avg_and_percentiles():
    sampler = LatencySampler()
    for seconds in [0.1, 0.2, 0.3, 0.4, 0.5]:  # 100..500 ms
        sampler.add(seconds)

    stats = sampler.stats_ms()
    assert stats["count"] == 5
    assert stats["avg_ms"] == 300.0
    assert stats["p50_ms"] == 300.0  # middle sample
    assert stats["p95_ms"] == 500.0  # highest sample


def test_pipeline_timing_report_fps():
    report = PipelineTimingReport(source_id="test")
    report.frames_processed = 150
    report.wall_seconds = 30.0
    assert report.fps == 5.0


def test_pipeline_timing_report_fps_no_division_by_zero():
    report = PipelineTimingReport(source_id="test")
    report.frames_processed = 0
    report.wall_seconds = 0.0
    assert report.fps == 0.0
