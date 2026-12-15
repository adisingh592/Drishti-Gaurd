#include "ingest/video_source.hpp"

#include <algorithm>
#include <cctype>

namespace ingest {

namespace {

bool is_all_digits(const std::string& s) {
  return !s.empty() && std::all_of(s.begin(), s.end(), [](unsigned char c) { return std::isdigit(c) != 0; });
}

}  // namespace

bool OpenCvVideoSource::open(const std::string& source) {
  // A plain integer string means "webcam index"; anything else is a
  // file path or stream URL — same convention as the temporary Python reader.
  if (is_all_digits(source)) {
    capture_.open(std::stoi(source));
  } else {
    capture_.open(source);
  }
  return capture_.isOpened();
}

bool OpenCvVideoSource::is_opened() const { return capture_.isOpened(); }

bool OpenCvVideoSource::read(cv::Mat& frame) { return capture_.read(frame); }

void OpenCvVideoSource::seek_to_start() { capture_.set(cv::CAP_PROP_POS_FRAMES, 0); }

void OpenCvVideoSource::release() { capture_.release(); }

}  // namespace ingest
