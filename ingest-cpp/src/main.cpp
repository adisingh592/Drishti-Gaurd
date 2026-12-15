#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "ingest/camera_capture.hpp"
#include "ingest/config.hpp"
#include "ingest/frame.hpp"
#include "ingest/publisher.hpp"
#include "ingest/ring_buffer.hpp"
#include "ingest/stream_sink.hpp"

namespace {

// A signal handler can only safely touch a lock-free atomic; everything
// else (logging, joining threads) happens on the main thread once it
// notices this flag.
std::atomic<bool> g_stop_requested{false};

void handle_shutdown_signal(int) { g_stop_requested.store(true); }

void install_signal_handlers() {
  std::signal(SIGINT, handle_shutdown_signal);
  std::signal(SIGTERM, handle_shutdown_signal);
}

std::string config_path_from_args(int argc, char** argv) {
  if (argc > 1) {
    return argv[1];
  }
  if (const char* env = std::getenv("CAMERAS_CONFIG")) {
    return env;
  }
  return "config/cameras.json";
}

}  // namespace

int main(int argc, char** argv) {
  const std::string config_path = config_path_from_args(argc, argv);

  ingest::Config config;
  try {
    config = ingest::load_config(config_path);
  } catch (const ingest::ConfigError& e) {
    std::cerr << "failed to load config \"" << config_path << "\": " << e.what() << std::endl;
    return 1;
  }

  install_signal_handlers();

  ingest::RedisStreamSink sink(config.redis_url);

  const std::size_t n = config.cameras.size();
  std::vector<std::unique_ptr<ingest::RingBuffer<ingest::Frame>>> buffers;
  std::vector<std::unique_ptr<ingest::CameraCapture>> captures;
  std::vector<std::unique_ptr<ingest::FramePublisher>> publishers;
  std::vector<std::thread> capture_threads;
  std::vector<std::thread> publisher_threads;
  buffers.reserve(n);
  captures.reserve(n);
  publishers.reserve(n);

  for (const auto& camera : config.cameras) {
    buffers.push_back(std::make_unique<ingest::RingBuffer<ingest::Frame>>(config.buffer_capacity));
    captures.push_back(std::make_unique<ingest::CameraCapture>(
        camera, *buffers.back(), std::chrono::milliseconds(config.reconnect_backoff_initial_ms),
        std::chrono::milliseconds(config.reconnect_backoff_max_ms)));
    publishers.push_back(std::make_unique<ingest::FramePublisher>(*buffers.back(), sink, config.frames_stream,
                                                                    config.frames_maxlen, config.jpeg_quality,
                                                                    config.resize_width));
    std::cout << "[ingest-cpp] camera=" << camera.camera_id << " source=" << camera.source
              << " target_fps=" << camera.target_fps << std::endl;
  }

  // One thread per camera per role: capture grabs frames at the camera's own
  // pace; publishing (resize + JPEG encode + Redis write) runs independently
  // so a slow encode or network hiccup never stalls the next grab.
  for (std::size_t i = 0; i < n; ++i) {
    capture_threads.emplace_back([&captures, i] { captures[i]->run(g_stop_requested); });
    publisher_threads.emplace_back([&publishers, i] { publishers[i]->run(); });
  }

  std::vector<ingest::CaptureStats> last_capture_stats(n);
  std::vector<ingest::PublisherStats> last_publisher_stats(n);
  auto last_log = std::chrono::steady_clock::now();

  // Poll every second so shutdown is responsive, but only log on the
  // configured interval.
  while (!g_stop_requested.load()) {
    std::this_thread::sleep_for(std::chrono::seconds(1));
    const auto now = std::chrono::steady_clock::now();
    const double elapsed_s = std::chrono::duration<double>(now - last_log).count();
    if (elapsed_s < static_cast<double>(config.stats_log_interval_s)) {
      continue;
    }

    for (std::size_t i = 0; i < n; ++i) {
      const auto capture_stats = captures[i]->stats();
      const auto publisher_stats = publishers[i]->stats();
      const double fps_captured =
          static_cast<double>(capture_stats.frames_captured - last_capture_stats[i].frames_captured) / elapsed_s;
      const double fps_published =
          static_cast<double>(publisher_stats.frames_published - last_publisher_stats[i].frames_published) /
          elapsed_s;

      std::cout << "[stats] camera=" << config.cameras[i].camera_id << " fps_captured=" << fps_captured
                << " fps_published=" << fps_published << " frames_dropped_total=" << buffers[i]->dropped()
                << " reconnects_total=" << capture_stats.reconnect_count
                << " encode_failures_total=" << publisher_stats.encode_failures << std::endl;

      last_capture_stats[i] = capture_stats;
      last_publisher_stats[i] = publisher_stats;
    }
    last_log = now;
  }

  std::cout << "[ingest-cpp] shutdown requested, stopping..." << std::endl;

  // Capture threads notice g_stop_requested and exit on their own; join
  // them first so no buffer gets a push after we start draining it.
  for (auto& t : capture_threads) {
    t.join();
  }
  // Unblocks any publisher thread parked in buffer->pop() and lets it drain
  // whatever is still queued before returning — the "flush" in graceful
  // shutdown.
  for (auto& buffer : buffers) {
    buffer->stop();
  }
  for (auto& t : publisher_threads) {
    t.join();
  }

  std::cout << "[ingest-cpp] stopped cleanly" << std::endl;
  return 0;
}
