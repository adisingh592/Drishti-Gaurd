#include "ingest/video_source.hpp"

#include <gtest/gtest.h>

using ingest::OpenCvVideoSource;

// SAMPLE_VIDEO_PATH is injected by CMake as an absolute path to
// benchmarks/sample_video.mp4, so this doesn't depend on the test's working
// directory.

TEST(VideoSourceTest, OpensAndReadsFramesFromRealVideoFile) {
  OpenCvVideoSource source;
  ASSERT_TRUE(source.open(SAMPLE_VIDEO_PATH));
  ASSERT_TRUE(source.is_opened());

  cv::Mat frame;
  ASSERT_TRUE(source.read(frame));
  EXPECT_FALSE(frame.empty());

  source.release();
  EXPECT_FALSE(source.is_opened());
}

TEST(VideoSourceTest, SeekToStartAllowsRereadingFromTheBeginning) {
  OpenCvVideoSource source;
  ASSERT_TRUE(source.open(SAMPLE_VIDEO_PATH));

  cv::Mat first_frame;
  ASSERT_TRUE(source.read(first_frame));

  cv::Mat frame;
  while (source.read(frame)) {
    // drain to EOF
  }

  source.seek_to_start();
  cv::Mat frame_after_seek;
  ASSERT_TRUE(source.read(frame_after_seek));
  EXPECT_EQ(frame_after_seek.size(), first_frame.size());
}

TEST(VideoSourceTest, FailsToOpenNonexistentFile) {
  OpenCvVideoSource source;
  EXPECT_FALSE(source.open("this/path/does/not/exist.mp4"));
}
