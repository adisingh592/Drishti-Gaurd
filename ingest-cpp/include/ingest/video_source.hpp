#pragma once

#include <string>

#include <opencv2/videoio.hpp>

namespace ingest {

// Thin seam around cv::VideoCapture. Its only purpose is to let
// CameraCapture's reconnect/backoff logic be unit-tested against a scripted
// fake instead of a real camera or video file.
class VideoSource {
 public:
  virtual ~VideoSource() = default;
  virtual bool open(const std::string& source) = 0;
  virtual bool is_opened() const = 0;
  virtual bool read(cv::Mat& frame) = 0;
  // Seeks back to the first frame. A no-op on sources that don't support
  // seeking (a live camera) — only meaningful for a finite file at EOF.
  virtual void seek_to_start() = 0;
  virtual void release() = 0;
};

class OpenCvVideoSource : public VideoSource {
 public:
  bool open(const std::string& source) override;
  bool is_opened() const override;
  bool read(cv::Mat& frame) override;
  void seek_to_start() override;
  void release() override;

 private:
  cv::VideoCapture capture_;
};

}  // namespace ingest
