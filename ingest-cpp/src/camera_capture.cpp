#include "ingest/camera_capture.hpp"

#include <algorithm>
#include <thread>
#include <utility>

#include "ingest/clock.hpp"

namespace ingest {

void real_sleep(std::chrono::milliseconds duration) { std::this_thread::sleep_for(duration); }

std::unique_ptr<VideoSource> make_opencv_video_source() { return std::make_unique<OpenCvVideoSource>(); }

CameraCapture::CameraCapture(Camera camera, RingBuffer<Frame>& buffer, std::chrono::milliseconds initial_backoff,
                              std::chrono::milliseconds max_backoff, SleepFn sleep_fn,
                              VideoSourceFactory source_factory)
    : camera_(std::move(camera)),
      buffer_(buffer),
      initial_backoff_(initial_backoff),
      max_backoff_(max_backoff),
      sleep_fn_(std::move(sleep_fn)),
      source_factory_(std::move(source_factory)) {}

void CameraCapture::run(const std::atomic<bool>& stop_requested) {
  std::chrono::milliseconds backoff = initial_backoff_;

  while (!stop_requested.load()) {
    auto source = source_factory_();
    if (!source->open(camera_.source) || !source->is_opened()) {
      record_reconnect();
      sleep_fn_(backoff);
      backoff = std::min(backoff * 2, max_backoff_);
      continue;
    }

    const auto [broke, frames_this_connection] = capture_until_broken_or_stopped(*source, stop_requested);
    source->release();

    if (frames_this_connection > 0) {
      // This connection actually worked for a while; forgive earlier
      // failures instead of punishing a camera that glitched once.
      backoff = initial_backoff_;
    }
    if (broke) {
      record_reconnect();
      sleep_fn_(backoff);
      backoff = std::min(backoff * 2, max_backoff_);
    }
  }
}

std::pair<bool, std::uint64_t> CameraCapture::capture_until_broken_or_stopped(
    VideoSource& source, const std::atomic<bool>& stop_requested) {
  std::uint64_t frames_captured = 0;
  const double fps = camera_.target_fps;
  const auto frame_interval = fps > 0.0 ? std::chrono::duration_cast<std::chrono::milliseconds>(
                                               std::chrono::duration<double>(1.0 / fps))
                                         : std::chrono::milliseconds(0);

  while (!stop_requested.load()) {
    cv::Mat frame;
    if (!source.read(frame)) {
      // Ambiguous on purpose: this could be a finite file at EOF (not a
      // real failure) or a genuinely dead stream. Seeking back and trying
      // once more tells them apart — a file succeeds again, a dead camera
      // still fails.
      source.seek_to_start();
      if (!source.read(frame)) {
        return {true, frames_captured};
      }
    }

    buffer_.push(Frame{camera_.camera_id, next_frame_id_++, now_ms(), std::move(frame)});
    ++frames_captured;
    record_frame_captured();

    if (frame_interval.count() > 0) {
      sleep_fn_(frame_interval);
    }
  }
  return {false, frames_captured};
}

void CameraCapture::record_frame_captured() {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  ++stats_.frames_captured;
}

void CameraCapture::record_reconnect() {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  ++stats_.reconnect_count;
}

CaptureStats CameraCapture::stats() const {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  return stats_;
}

}  // namespace ingest
