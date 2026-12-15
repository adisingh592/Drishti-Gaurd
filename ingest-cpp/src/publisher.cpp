#include "ingest/publisher.hpp"

#include <utility>

#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

namespace ingest {

FramePublisher::FramePublisher(RingBuffer<Frame>& buffer, StreamSink& sink, std::string stream_name,
                                long long maxlen, int jpeg_quality, int resize_width)
    : buffer_(buffer),
      sink_(sink),
      stream_name_(std::move(stream_name)),
      maxlen_(maxlen),
      jpeg_quality_(jpeg_quality),
      resize_width_(resize_width) {}

void FramePublisher::run() {
  while (true) {
    auto frame = buffer_.pop();
    if (!frame.has_value()) {
      break;  // buffer was stopped and has fully drained
    }
    publish_one(std::move(*frame));
  }
}

void FramePublisher::publish_one(Frame frame) {
  cv::Mat image = frame.image;
  if (resize_width_ > 0 && image.cols > resize_width_) {
    const double scale = static_cast<double>(resize_width_) / image.cols;
    cv::resize(image, image, cv::Size(resize_width_, static_cast<int>(image.rows * scale)));
  }

  std::vector<uchar> encoded;
  const std::vector<int> params{cv::IMWRITE_JPEG_QUALITY, jpeg_quality_};
  if (!cv::imencode(".jpg", image, encoded, params)) {
    record_encode_failure();
    return;
  }

  // Built with an explicit length, not from a C-string, so embedded JPEG
  // bytes that happen to be 0x00 don't truncate the payload.
  const std::string jpeg_bytes(reinterpret_cast<const char*>(encoded.data()), encoded.size());

  const std::vector<std::pair<std::string, std::string>> fields{
      {"camera_id", frame.camera_id},
      {"frame_id", std::to_string(frame.frame_id)},
      {"captured_at", std::to_string(frame.captured_at_ms)},
      {"jpeg", jpeg_bytes},
  };

  sink_.xadd(stream_name_, maxlen_, fields);
  record_published();
}

void FramePublisher::record_published() {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  ++stats_.frames_published;
}

void FramePublisher::record_encode_failure() {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  ++stats_.encode_failures;
}

PublisherStats FramePublisher::stats() const {
  std::lock_guard<std::mutex> lock(stats_mutex_);
  return stats_;
}

}  // namespace ingest
