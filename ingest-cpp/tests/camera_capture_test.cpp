#include "ingest/camera_capture.hpp"

#include <atomic>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

#include <gtest/gtest.h>

namespace {

using ingest::Camera;
using ingest::CameraCapture;
using ingest::Frame;
using ingest::RingBuffer;
using ingest::VideoSource;

// A scripted VideoSource for exercising CameraCapture's reconnect/backoff
// logic without a real camera. open() fails `fail_opens` times before
// succeeding; once open, read() yields frame_values in order, then reports
// EOF (false) — seek_to_start() loops back to the first one, matching a
// looped finite video file. An EMPTY frame_values makes read() fail forever,
// even right after a seek, simulating a camera that connects but never
// actually delivers a frame.
class FakeVideoSource : public VideoSource {
 public:
  FakeVideoSource(std::vector<int> frame_values, int fail_opens)
      : frame_values_(std::move(frame_values)), fail_opens_remaining_(fail_opens) {}

  bool open(const std::string&) override {
    ++open_calls;
    if (fail_opens_remaining_ > 0) {
      --fail_opens_remaining_;
      return false;
    }
    opened_ = true;
    index_ = 0;
    return true;
  }

  bool is_opened() const override { return opened_; }

  bool read(cv::Mat& frame) override {
    if (index_ >= frame_values_.size()) {
      return false;
    }
    frame = cv::Mat(1, 1, CV_32S, cv::Scalar(frame_values_[index_]));
    ++index_;
    return true;
  }

  void seek_to_start() override {
    ++seek_calls;
    index_ = 0;
  }

  void release() override {
    ++release_calls;
    opened_ = false;
  }

  int open_calls = 0;
  int seek_calls = 0;
  int release_calls = 0;

 private:
  std::vector<int> frame_values_;
  std::size_t index_ = 0;
  int fail_opens_remaining_;
  bool opened_ = false;
};

// VideoSourceFactory must return a normally-owned std::unique_ptr<VideoSource>
// (fixed to the default deleter), but the whole point of these tests is for
// the SAME scripted instance (and its call counters) to survive every
// open()/release() cycle CameraCapture's reconnect loop runs it through. This
// forwards every call to a shared instance instead, so each reconnect gets a
// freshly, safely heap-allocated (and deletable) handle to that same target.
class ForwardingVideoSource : public VideoSource {
 public:
  explicit ForwardingVideoSource(std::shared_ptr<VideoSource> target) : target_(std::move(target)) {}
  bool open(const std::string& source) override { return target_->open(source); }
  bool is_opened() const override { return target_->is_opened(); }
  bool read(cv::Mat& frame) override { return target_->read(frame); }
  void seek_to_start() override { target_->seek_to_start(); }
  void release() override { target_->release(); }

 private:
  std::shared_ptr<VideoSource> target_;
};

ingest::VideoSourceFactory factory_for(std::shared_ptr<FakeVideoSource> fake) {
  return [fake] { return std::make_unique<ForwardingVideoSource>(fake); };
}

// A source that opens fine but, after yielding `frames_before_break` frames,
// fails forever — seek_to_start() can't recover it, modeling a camera that
// genuinely dies mid-stream rather than a file hitting a loopable EOF.
class BreaksAfterNFramesSource : public VideoSource {
 public:
  explicit BreaksAfterNFramesSource(int frames_before_break) : frames_before_break_(frames_before_break) {}

  bool open(const std::string&) override {
    opened_ = true;
    emitted_ = 0;
    return true;
  }
  bool is_opened() const override { return opened_; }
  bool read(cv::Mat& frame) override {
    if (emitted_ >= frames_before_break_) {
      return false;
    }
    frame = cv::Mat(1, 1, CV_32S, cv::Scalar(emitted_));
    ++emitted_;
    return true;
  }
  void seek_to_start() override {}  // intentionally no recovery
  void release() override { opened_ = false; }

 private:
  int frames_before_break_;
  int emitted_ = 0;
  bool opened_ = false;
};

// First connection attempt gets the source that breaks after a couple of
// frames; every attempt after that gets the (shared, healthy) fake — models
// "camera dropped once, then came back on reconnect."
ingest::VideoSourceFactory reconnect_once_factory(std::shared_ptr<FakeVideoSource> healthy_fake) {
  auto call_count = std::make_shared<int>(0);
  return [healthy_fake, call_count]() -> std::unique_ptr<VideoSource> {
    ++*call_count;
    if (*call_count == 1) {
      return std::make_unique<BreaksAfterNFramesSource>(2);
    }
    return std::make_unique<ForwardingVideoSource>(healthy_fake);
  };
}

}  // namespace

TEST(CameraCaptureTest, LoopsOnFiniteVideoWithoutTriggeringReconnect) {
  auto fake = std::make_shared<FakeVideoSource>(std::vector<int>{1, 2, 3}, /*fail_opens=*/0);
  RingBuffer<Frame> buffer(16);
  Camera camera{"cam1", "fake", /*target_fps=*/1000.0};
  std::atomic<bool> stop{false};
  std::atomic<int> sleep_calls{0};
  constexpr int kFramesToWaitFor = 8;  // > 3, so it must have looped at least twice

  CameraCapture capture(
      camera, buffer, std::chrono::milliseconds(1000), std::chrono::milliseconds(30000),
      [&](std::chrono::milliseconds) {
        if (++sleep_calls >= kFramesToWaitFor) {
          stop = true;
        }
      },
      factory_for(fake));

  std::thread runner([&] { capture.run(stop); });
  runner.join();

  EXPECT_GE(capture.stats().frames_captured, static_cast<std::uint64_t>(kFramesToWaitFor));
  EXPECT_EQ(capture.stats().reconnect_count, 0u);
  EXPECT_GE(fake->seek_calls, 2);  // looped at least twice to produce 8 frames from only 3
}

TEST(CameraCaptureTest, ReconnectsWithGrowingBackoffOnOpenFailureThenSucceeds) {
  auto fake = std::make_shared<FakeVideoSource>(std::vector<int>{1}, /*fail_opens=*/3);
  RingBuffer<Frame> buffer(4);
  Camera camera{"cam1", "fake", /*target_fps=*/1000.0};
  std::atomic<bool> stop{false};
  std::vector<std::chrono::milliseconds> recorded;
  std::mutex recorded_mutex;

  CameraCapture capture(
      camera, buffer, std::chrono::milliseconds(1000), std::chrono::milliseconds(30000),
      [&](std::chrono::milliseconds duration) {
        std::lock_guard<std::mutex> lock(recorded_mutex);
        recorded.push_back(duration);
        if (recorded.size() >= 4) {  // 3 failed-open backoffs + 1 post-connect pacing wait
          stop = true;
        }
      },
      factory_for(fake));

  std::thread runner([&] { capture.run(stop); });
  runner.join();

  ASSERT_GE(recorded.size(), 3u);
  EXPECT_EQ(recorded[0], std::chrono::milliseconds(1000));
  EXPECT_EQ(recorded[1], std::chrono::milliseconds(2000));
  EXPECT_EQ(recorded[2], std::chrono::milliseconds(4000));
  EXPECT_EQ(capture.stats().reconnect_count, 3u);
  EXPECT_GE(capture.stats().frames_captured, 1u);
  EXPECT_EQ(fake->open_calls, 4);  // 3 failures + 1 success
}

TEST(CameraCaptureTest, BackoffKeepsGrowingWhenConnectionNeverDeliversAFrame) {
  auto fake = std::make_shared<FakeVideoSource>(std::vector<int>{}, /*fail_opens=*/0);
  RingBuffer<Frame> buffer(4);
  Camera camera{"cam1", "fake", /*target_fps=*/1000.0};
  std::atomic<bool> stop{false};
  std::vector<std::chrono::milliseconds> recorded;
  std::mutex recorded_mutex;
  constexpr std::size_t kReconnectsToWaitFor = 6;

  CameraCapture capture(
      camera, buffer, std::chrono::milliseconds(1000), std::chrono::milliseconds(30000),
      [&](std::chrono::milliseconds duration) {
        std::lock_guard<std::mutex> lock(recorded_mutex);
        recorded.push_back(duration);
        if (recorded.size() >= kReconnectsToWaitFor) {
          stop = true;
        }
      },
      factory_for(fake));

  std::thread runner([&] { capture.run(stop); });
  runner.join();

  ASSERT_EQ(recorded.size(), kReconnectsToWaitFor);
  EXPECT_EQ(recorded[0], std::chrono::milliseconds(1000));
  EXPECT_EQ(recorded[1], std::chrono::milliseconds(2000));
  EXPECT_EQ(recorded[2], std::chrono::milliseconds(4000));
  EXPECT_EQ(recorded[3], std::chrono::milliseconds(8000));
  EXPECT_EQ(recorded[4], std::chrono::milliseconds(16000));
  EXPECT_EQ(recorded[5], std::chrono::milliseconds(30000));  // capped at max_backoff
  EXPECT_EQ(capture.stats().frames_captured, 0u);
  EXPECT_EQ(capture.stats().reconnect_count, kReconnectsToWaitFor);
  EXPECT_EQ(fake->open_calls, static_cast<int>(kReconnectsToWaitFor));
}

TEST(CameraCaptureTest, FrameIdsStayMonotonicAcrossAReconnect) {
  // The first connection breaks after 2 frames, forcing exactly one
  // reconnect; the second connection is healthy and loops forever. This
  // checks frame_id keeps counting up across that reconnect instead of
  // resetting to 0 on the fresh connection.
  auto healthy = std::make_shared<FakeVideoSource>(std::vector<int>{10, 20, 30}, /*fail_opens=*/0);
  RingBuffer<Frame> buffer(16);
  Camera camera{"cam1", "fake", /*target_fps=*/1000.0};
  std::atomic<bool> stop{false};
  std::atomic<int> sleep_calls{0};
  constexpr int kStopAfterSleepCalls = 10;  // comfortably past the reconnect boundary
  constexpr int kFramesToCheck = 6;         // guaranteed already pushed by kStopAfterSleepCalls

  CameraCapture capture(
      camera, buffer, std::chrono::milliseconds(1), std::chrono::milliseconds(2),
      [&](std::chrono::milliseconds) {
        if (++sleep_calls >= kStopAfterSleepCalls) {
          stop = true;
        }
      },
      reconnect_once_factory(healthy));

  std::thread runner([&] { capture.run(stop); });

  std::vector<std::uint64_t> seen_ids;
  for (int i = 0; i < kFramesToCheck; ++i) {
    auto item = buffer.pop();
    ASSERT_TRUE(item.has_value());
    seen_ids.push_back(item->frame_id);
  }
  stop = true;
  runner.join();

  ASSERT_EQ(capture.stats().reconnect_count, 1u);
  for (std::size_t i = 1; i < seen_ids.size(); ++i) {
    EXPECT_EQ(seen_ids[i], seen_ids[i - 1] + 1)
        << "frame_id must increase by exactly 1 each frame, even across a reconnect";
  }
}
