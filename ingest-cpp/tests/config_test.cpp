#include "ingest/config.hpp"

#include <cstdio>
#include <fstream>

#include <gtest/gtest.h>

using ingest::Config;
using ingest::ConfigError;
using ingest::load_config;
using ingest::parse_config;

TEST(ConfigTest, ParsesCamerasAndAppliesDefaultsForOmittedFields) {
  const std::string json = R"({
    "cameras": [
      {"camera_id": "cam1", "source": "/samples/sample_video.mp4", "target_fps": 10}
    ]
  })";

  Config config = parse_config(json);

  EXPECT_EQ(config.redis_url, "redis://localhost:6379");
  EXPECT_EQ(config.frames_stream, "frames");
  EXPECT_EQ(config.jpeg_quality, 80);
  ASSERT_EQ(config.cameras.size(), 1u);
  EXPECT_EQ(config.cameras[0].camera_id, "cam1");
  EXPECT_EQ(config.cameras[0].source, "/samples/sample_video.mp4");
  EXPECT_DOUBLE_EQ(config.cameras[0].target_fps, 10.0);
}

TEST(ConfigTest, OverridesDefaultsWhenFieldsArePresent) {
  const std::string json = R"({
    "redis_url": "redis://redis:6379",
    "frames_stream": "custom-frames",
    "jpeg_quality": 60,
    "cameras": [
      {"camera_id": "cam1", "source": "0", "target_fps": 15}
    ]
  })";

  Config config = parse_config(json);

  EXPECT_EQ(config.redis_url, "redis://redis:6379");
  EXPECT_EQ(config.frames_stream, "custom-frames");
  EXPECT_EQ(config.jpeg_quality, 60);
}

TEST(ConfigTest, SupportsMultipleCamerasWithDifferentFps) {
  const std::string json = R"({
    "cameras": [
      {"camera_id": "cam1", "source": "a.mp4", "target_fps": 10},
      {"camera_id": "cam2", "source": "b.mp4", "target_fps": 25}
    ]
  })";

  Config config = parse_config(json);

  ASSERT_EQ(config.cameras.size(), 2u);
  EXPECT_EQ(config.cameras[1].camera_id, "cam2");
  EXPECT_DOUBLE_EQ(config.cameras[1].target_fps, 25.0);
}

TEST(ConfigTest, RejectsMalformedJson) {
  EXPECT_THROW(parse_config("{not valid json"), ConfigError);
}

TEST(ConfigTest, RejectsMissingCamerasArray) {
  EXPECT_THROW(parse_config(R"({"redis_url": "redis://localhost:6379"})"), ConfigError);
}

TEST(ConfigTest, RejectsEmptyCamerasArray) {
  EXPECT_THROW(parse_config(R"({"cameras": []})"), ConfigError);
}

TEST(ConfigTest, RejectsCameraMissingSource) {
  EXPECT_THROW(parse_config(R"({"cameras": [{"camera_id": "cam1", "target_fps": 10}]})"), ConfigError);
}

TEST(ConfigTest, RejectsCameraMissingTargetFps) {
  EXPECT_THROW(parse_config(R"({"cameras": [{"camera_id": "cam1", "source": "a.mp4"}]})"), ConfigError);
}

TEST(ConfigTest, RejectsNonPositiveTargetFps) {
  EXPECT_THROW(
      parse_config(R"({"cameras": [{"camera_id": "cam1", "source": "a.mp4", "target_fps": 0}]})"), ConfigError);
}

TEST(ConfigTest, RejectsDuplicateCameraIds) {
  const std::string json = R"({
    "cameras": [
      {"camera_id": "cam1", "source": "a.mp4", "target_fps": 10},
      {"camera_id": "cam1", "source": "b.mp4", "target_fps": 10}
    ]
  })";
  EXPECT_THROW(parse_config(json), ConfigError);
}

TEST(ConfigTest, LoadConfigReadsFromFile) {
  const std::string path = "test_config_load.json";
  {
    std::ofstream out(path);
    out << R"({"cameras": [{"camera_id": "cam1", "source": "a.mp4", "target_fps": 10}]})";
  }

  Config config = load_config(path);

  EXPECT_EQ(config.cameras.size(), 1u);
  std::remove(path.c_str());
}

TEST(ConfigTest, LoadConfigThrowsOnMissingFile) {
  EXPECT_THROW(load_config("does_not_exist.json"), ConfigError);
}
