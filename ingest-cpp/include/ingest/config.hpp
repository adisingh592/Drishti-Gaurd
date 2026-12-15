#pragma once

#include <cstddef>
#include <stdexcept>
#include <string>
#include <vector>

namespace ingest {

struct Camera {
  std::string camera_id;
  std::string source;  // video file path, RTSP/HTTP URL, or webcam index as a string
  double target_fps;
};

struct Config {
  std::string redis_url = "redis://localhost:6379";
  std::string frames_stream = "frames";
  long frames_maxlen = 2000;
  int jpeg_quality = 80;
  int resize_width = 640;
  std::size_t buffer_capacity = 30;
  long reconnect_backoff_initial_ms = 1000;
  long reconnect_backoff_max_ms = 30000;
  long stats_log_interval_s = 10;
  std::vector<Camera> cameras;
};

class ConfigError : public std::runtime_error {
 public:
  explicit ConfigError(const std::string& message) : std::runtime_error(message) {}
};

// Reads and validates a JSON config file. Throws ConfigError for anything
// wrong with it: missing file, malformed JSON, or a missing/invalid field.
Config load_config(const std::string& path);

// Same validation as load_config, but from an already-read JSON string.
// Exposed so tests can check parsing/validation without writing temp files.
Config parse_config(const std::string& json_text);

}  // namespace ingest
