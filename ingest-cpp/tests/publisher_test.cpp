#include "ingest/publisher.hpp"

#include <algorithm>
#include <mutex>
#include <optional>
#include <thread>
#include <vector>

#include <gtest/gtest.h>
#include <opencv2/imgcodecs.hpp>

namespace {

using ingest::Frame;
using ingest::FramePublisher;
using ingest::RingBuffer;
using ingest::StreamSink;

class FakeStreamSink : public StreamSink {
 public:
  struct Call {
    std::string stream;
    long long maxlen;
    std::vector<std::pair<std::string, std::string>> fields;
  };

  void xadd(const std::string& stream, long long maxlen,
            const std::vector<std::pair<std::string, std::string>>& fields) override {
    std::lock_guard<std::mutex> lock(mutex_);
    calls_.push_back({stream, maxlen, fields});
  }

  std::vector<Call> calls() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return calls_;
  }

 private:
  mutable std::mutex mutex_;
  std::vector<Call> calls_;
};

std::optional<std::string> field(const FakeStreamSink::Call& call, const std::string& name) {
  auto it = std::find_if(call.fields.begin(), call.fields.end(),
                          [&](const auto& kv) { return kv.first == name; });
  if (it == call.fields.end()) {
    return std::nullopt;
  }
  return it->second;
}

}  // namespace

TEST(FramePublisherTest, PublishesFieldsMatchingTheStreamContract) {
  RingBuffer<Frame> buffer(4);
  FakeStreamSink sink;
  FramePublisher publisher(buffer, sink, "frames", /*maxlen=*/2000, /*jpeg_quality=*/80, /*resize_width=*/640);

  cv::Mat image(100, 200, CV_8UC3, cv::Scalar(10, 20, 30));
  buffer.push(Frame{"cam1", 42, 1700000000000, image});
  buffer.stop();

  publisher.run();

  auto calls = sink.calls();
  ASSERT_EQ(calls.size(), 1u);
  EXPECT_EQ(calls[0].stream, "frames");
  EXPECT_EQ(calls[0].maxlen, 2000);
  EXPECT_EQ(field(calls[0], "camera_id"), "cam1");
  EXPECT_EQ(field(calls[0], "frame_id"), "42");
  EXPECT_EQ(field(calls[0], "captured_at"), "1700000000000");

  auto jpeg_field = field(calls[0], "jpeg");
  ASSERT_TRUE(jpeg_field.has_value());
  EXPECT_FALSE(jpeg_field->empty());

  // Round-trip the JPEG bytes back through OpenCV to confirm they're a real,
  // decodable image and not corrupted by the std::string construction.
  std::vector<uchar> bytes(jpeg_field->begin(), jpeg_field->end());
  cv::Mat decoded = cv::imdecode(bytes, cv::IMREAD_COLOR);
  EXPECT_FALSE(decoded.empty());

  EXPECT_EQ(publisher.stats().frames_published, 1u);
  EXPECT_EQ(publisher.stats().encode_failures, 0u);
}

TEST(FramePublisherTest, ResizesFramesWiderThanConfiguredWidth) {
  RingBuffer<Frame> buffer(4);
  FakeStreamSink sink;
  FramePublisher publisher(buffer, sink, "frames", /*maxlen=*/2000, /*jpeg_quality=*/80, /*resize_width=*/100);

  cv::Mat wide_image(240, 400, CV_8UC3, cv::Scalar(5, 5, 5));  // 400 wide > 100 target
  buffer.push(Frame{"cam1", 0, 0, wide_image});
  buffer.stop();

  publisher.run();

  auto calls = sink.calls();
  ASSERT_EQ(calls.size(), 1u);
  auto jpeg_field = field(calls[0], "jpeg");
  ASSERT_TRUE(jpeg_field.has_value());

  std::vector<uchar> bytes(jpeg_field->begin(), jpeg_field->end());
  cv::Mat decoded = cv::imdecode(bytes, cv::IMREAD_COLOR);
  EXPECT_EQ(decoded.cols, 100);
  EXPECT_EQ(decoded.rows, 60);  // aspect ratio preserved: 240 * (100/400)
}

TEST(FramePublisherTest, DoesNotResizeFramesAlreadyNarrowerThanTarget) {
  RingBuffer<Frame> buffer(4);
  FakeStreamSink sink;
  FramePublisher publisher(buffer, sink, "frames", /*maxlen=*/2000, /*jpeg_quality=*/80, /*resize_width=*/640);

  cv::Mat narrow_image(100, 200, CV_8UC3, cv::Scalar(5, 5, 5));  // 200 < 640 target
  buffer.push(Frame{"cam1", 0, 0, narrow_image});
  buffer.stop();

  publisher.run();

  auto jpeg_field = field(sink.calls()[0], "jpeg");
  std::vector<uchar> bytes(jpeg_field->begin(), jpeg_field->end());
  cv::Mat decoded = cv::imdecode(bytes, cv::IMREAD_COLOR);
  EXPECT_EQ(decoded.cols, 200);
  EXPECT_EQ(decoded.rows, 100);
}

TEST(FramePublisherTest, RunReturnsPromptlyWhenBufferStopsWithNothingPending) {
  RingBuffer<Frame> buffer(4);
  FakeStreamSink sink;
  FramePublisher publisher(buffer, sink, "frames", 2000, 80, 640);

  buffer.stop();
  publisher.run();  // must return, not hang

  EXPECT_TRUE(sink.calls().empty());
  EXPECT_EQ(publisher.stats().frames_published, 0u);
}

TEST(FramePublisherTest, DrainsAllQueuedFramesBeforeReturningAfterStop) {
  RingBuffer<Frame> buffer(8);
  FakeStreamSink sink;
  FramePublisher publisher(buffer, sink, "frames", 2000, 80, 640);

  cv::Mat image(10, 10, CV_8UC3, cv::Scalar(1, 1, 1));
  for (int i = 0; i < 5; ++i) {
    buffer.push(Frame{"cam1", static_cast<std::uint64_t>(i), i, image});
  }
  buffer.stop();  // no more pushes, but 5 items are still queued

  publisher.run();

  EXPECT_EQ(sink.calls().size(), 5u);
  EXPECT_EQ(publisher.stats().frames_published, 5u);
}
