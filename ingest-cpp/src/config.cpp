#include "ingest/config.hpp"

#include <fstream>
#include <set>
#include <sstream>

#include <nlohmann/json.hpp>

namespace ingest {

namespace {

using nlohmann::json;

template <typename T>
T get_or(const json& root, const char* key, T default_value) {
  if (!root.contains(key)) {
    return default_value;
  }
  return root.at(key).get<T>();
}

Camera parse_camera(const json& j, std::size_t index) {
  if (!j.contains("camera_id") || !j.at("camera_id").is_string()) {
    throw ConfigError("cameras[" + std::to_string(index) + "] needs a string \"camera_id\"");
  }
  const std::string camera_id = j.at("camera_id").get<std::string>();

  if (!j.contains("source") || !j.at("source").is_string()) {
    throw ConfigError("camera \"" + camera_id + "\" needs a string \"source\"");
  }
  if (!j.contains("target_fps") || !j.at("target_fps").is_number()) {
    throw ConfigError("camera \"" + camera_id + "\" needs a numeric \"target_fps\"");
  }

  Camera camera;
  camera.camera_id = camera_id;
  camera.source = j.at("source").get<std::string>();
  camera.target_fps = j.at("target_fps").get<double>();
  if (camera.target_fps <= 0.0) {
    throw ConfigError("camera \"" + camera_id + "\" needs target_fps > 0");
  }
  return camera;
}

}  // namespace

Config parse_config(const std::string& json_text) {
  json root;
  try {
    root = json::parse(json_text);
  } catch (const json::parse_error& e) {
    throw ConfigError(std::string("malformed JSON config: ") + e.what());
  }

  if (!root.contains("cameras") || !root.at("cameras").is_array() || root.at("cameras").empty()) {
    throw ConfigError("config must have a non-empty \"cameras\" array");
  }

  Config config;
  config.redis_url = get_or(root, "redis_url", config.redis_url);
  config.frames_stream = get_or(root, "frames_stream", config.frames_stream);
  config.frames_maxlen = get_or(root, "frames_maxlen", config.frames_maxlen);
  config.jpeg_quality = get_or(root, "jpeg_quality", config.jpeg_quality);
  config.resize_width = get_or(root, "resize_width", config.resize_width);
  config.buffer_capacity = get_or(root, "buffer_capacity", config.buffer_capacity);
  config.reconnect_backoff_initial_ms =
      get_or(root, "reconnect_backoff_initial_ms", config.reconnect_backoff_initial_ms);
  config.reconnect_backoff_max_ms = get_or(root, "reconnect_backoff_max_ms", config.reconnect_backoff_max_ms);
  config.stats_log_interval_s = get_or(root, "stats_log_interval_s", config.stats_log_interval_s);

  std::size_t index = 0;
  std::set<std::string> seen_ids;
  for (const auto& camera_json : root.at("cameras")) {
    Camera camera = parse_camera(camera_json, index++);
    if (!seen_ids.insert(camera.camera_id).second) {
      throw ConfigError("duplicate camera_id in config: \"" + camera.camera_id + "\"");
    }
    config.cameras.push_back(std::move(camera));
  }

  return config;
}

Config load_config(const std::string& path) {
  std::ifstream file(path);
  if (!file.is_open()) {
    throw ConfigError("could not open config file: " + path);
  }
  std::ostringstream buffer;
  buffer << file.rdbuf();
  return parse_config(buffer.str());
}

}  // namespace ingest
