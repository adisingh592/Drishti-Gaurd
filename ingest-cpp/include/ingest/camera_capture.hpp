#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <utility>

#include "ingest/config.hpp"
#include "ingest/frame.hpp"
#include "ingest/ring_buffer.hpp"
#include "ingest/video_source.hpp"

namespace ingest {

struct CaptureStats {
  std::uint64_t frames_captured = 0;
  std::uint64_t reconnect_count = 0;
};

using SleepFn = std::function<void(std::chrono::milliseconds)>;
using VideoSourceFactory = std::function<std::unique_ptr<VideoSource>()>;

void real_sleep(std::chrono::milliseconds duration);
std::unique_ptr<VideoSource> make_opencv_video_source();

// Captures frames from one camera on the calling thread until
// stop_requested becomes true, pushing each into `buffer`. Meant to run on
// its own std::thread per camera, so one camera's reconnect loop can never
// block or slow down another camera's capture.
//
// On an unopenable or broken source, it reconnects with exponential backoff
// (1s, 2s, 4s, ... capped at max_backoff). The backoff only resets once a
// connection actually delivers a frame — a connection that opens but never
// produces anything (e.g. a stale RTSP handshake) must not be retried as
// fast as a healthy camera that glitched once after streaming for an hour.
//
// Hitting EOF on a finite video file is not treated as a failure: the
// source is seeked back to frame 0 and capture continues, so a short test
// clip behaves like a continuous feed (matching the temporary Python
// reader). A source is only "broken" if a retry immediately after that
// seek still fails to read.
class CameraCapture {
 public:
  CameraCapture(Camera camera, RingBuffer<Frame>& buffer, std::chrono::milliseconds initial_backoff,
                std::chrono::milliseconds max_backoff, SleepFn sleep_fn = real_sleep,
                VideoSourceFactory source_factory = make_opencv_video_source);

  void run(const std::atomic<bool>& stop_requested);

  CaptureStats stats() const;

 private:
  // Captures frames from an already-opened source until it breaks or
  // stop_requested is set. Returns whether the source broke (as opposed to
  // a clean stop) and how many frames this connection delivered.
  std::pair<bool, std::uint64_t> capture_until_broken_or_stopped(VideoSource& source,
                                                                   const std::atomic<bool>& stop_requested);

  void record_frame_captured();
  void record_reconnect();

  Camera camera_;
  RingBuffer<Frame>& buffer_;
  std::chrono::milliseconds initial_backoff_;
  std::chrono::milliseconds max_backoff_;
  SleepFn sleep_fn_;
  VideoSourceFactory source_factory_;
  // Monotonic for this camera's whole lifetime (per docs/stream_contract.md),
  // so it must survive across reconnects rather than resetting per-connection.
  std::uint64_t next_frame_id_ = 0;

  mutable std::mutex stats_mutex_;
  CaptureStats stats_;
};

}  // namespace ingest
